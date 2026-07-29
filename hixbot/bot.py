from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from .config import Settings
from .dashboard import DashboardServer
from .decision_log import configure_decision_logger, log_event
from .learning import LearnChannelSource, LearnChannelUnavailable, LearnRunConfig, LearnRunner
from .models import BufferedMessage, LearnSourceMessage, ProfileHistoryEntry, RetrievedChunk
from .persona import PersonaProfileUpdater
from .policy import ResponsePolicyEngine
from .prompts import (
    NO_SUMMARY_TOKEN,
    STAY_QUIET_TOKEN,
    build_reply_messages,
    build_summary_messages,
    matches_sentinel,
)
from .providers import build_chat_provider, build_embedding_provider
from .retriever import QdrantRetriever, WikiIndexer
from .response_judge import ResponseJudge
from .storage import SQLiteStore, now_ts
from .tone import ToneProfileUpdater
from .wiki import DISCORD_MESSAGE_CHAR_LIMIT, WikiManager, format_retrieved_context

try:
    import discord
    from discord import app_commands
except ImportError:  # pragma: no cover - only relevant before dependencies are installed
    discord = None  # type: ignore[assignment]
    app_commands = None  # type: ignore[assignment]


LOGGER = logging.getLogger(__name__)
_DiscordClientBase = discord.Client if discord is not None else object


class HixbotClient(_DiscordClientBase):  # type: ignore[misc, valid-type]
    def __init__(self, settings: Settings) -> None:
        if discord is None or app_commands is None:
            raise RuntimeError("discord.py is not installed. Run `pip install -e .` first.")
        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        intents.messages = True
        super().__init__(intents=intents)

        self.settings = settings
        self.tree = app_commands.CommandTree(self)
        self.store = SQLiteStore(
            settings.data_dir / "hixbot.sqlite3",
            message_ttl_seconds=settings.message_ttl_seconds,
            default_cooldown_seconds=settings.default_reply_cooldown_seconds,
        )
        self.chat = build_chat_provider(settings)
        self.embeddings = build_embedding_provider(settings)
        self.wiki = WikiManager(settings.data_dir)
        self.retriever = QdrantRetriever(
            settings.qdrant_url,
            settings.qdrant_collection_prefix,
            timeout_seconds=settings.qdrant_timeout_seconds,
            health_timeout_seconds=settings.llm_health_timeout_seconds,
        )
        self.indexer = WikiIndexer(self.wiki, self.retriever, self.embeddings)
        self.persona_updater = PersonaProfileUpdater(
            store=self.store,
            chat=self.chat,
            temperature=settings.persona_update_temperature,
            max_tokens=settings.persona_update_max_tokens,
        )
        self.tone_updater = ToneProfileUpdater(
            store=self.store,
            chat=self.chat,
            temperature=settings.tone_update_temperature,
            max_tokens=settings.tone_update_max_tokens,
        )
        self.decision_logger = configure_decision_logger(settings.decision_log_path)
        self.response_judge = ResponseJudge(chat=self.chat, decision_logger=self.decision_logger)
        self.policy_engine = ResponsePolicyEngine()
        self.dashboard = DashboardServer(self)
        self._summary_task: asyncio.Task[None] | None = None
        self._learn_tasks: dict[int, asyncio.Task[None]] = {}

    async def setup_hook(self) -> None:
        self._register_commands()
        if self.settings.discord_guild_ids:
            for guild_id in self.settings.discord_guild_ids:
                guild = discord.Object(id=guild_id)
                self.tree.copy_global_to(guild=guild)
                await self.tree.sync(guild=guild)
                LOGGER.info("Synced commands to guild %s", guild_id)
        else:
            await self.tree.sync()
            LOGGER.info("Synced global commands")
        self._summary_task = asyncio.create_task(self._summary_loop())
        if self.settings.dashboard_enabled:
            await self.dashboard.start(self.settings.dashboard_host, self.settings.dashboard_port)
            LOGGER.info(
                "Dashboard listening on http://%s:%s",
                self.settings.dashboard_host,
                self.settings.dashboard_port,
            )

    async def close(self) -> None:
        if self._summary_task:
            self._summary_task.cancel()
        for task in self._learn_tasks.values():
            task.cancel()
        await self.dashboard.stop()
        self.store.close()
        await super().close()

    async def on_ready(self) -> None:
        LOGGER.info("Logged in as %s", self.user)

    async def on_message(self, message: "discord.Message") -> None:
        if message.guild is None or self.user is None:
            return
        content = (message.content or "").strip()
        guild_id = int(message.guild.id)
        channel_id = int(message.channel.id)
        policy = self.store.resolve_channel_policy(guild_id, channel_id)
        current_ts = now_ts()

        if message.author.bot:
            return
        if not policy.observe_enabled:
            return
        current_buffer_id: int | None = None
        if policy.remember_enabled and content:
            current_buffer_id = self.store.append_buffer_message(
                guild_id=guild_id,
                channel_id=channel_id,
                author_id=int(message.author.id),
                author_name=message.author.display_name,
                content=content,
                created_at=current_ts,
            )

        bot_mentioned = any(user.id == self.user.id for user in message.mentions)
        replied_to_bot = bool(message.reference and message.reference.resolved and getattr(message.reference.resolved.author, "id", None) == self.user.id)
        recent_for_judge = self._recent_response_context(guild_id, channel_id, at=current_ts) if policy.remember_enabled and content else []
        decision = self.policy_engine.decide(
            guild_id=guild_id,
            channel_id=channel_id,
            content=content,
            author_is_bot=message.author.bot,
            channel_policy=policy,
            is_muted=self.store.is_muted(guild_id, channel_id),
            bot_mentioned=bot_mentioned,
            replied_to_bot=replied_to_bot,
            has_recent_context=self._has_recent_response_context(recent_for_judge, now=current_ts),
            judge_cooldown_seconds=self.settings.response_judge_cooldown_seconds,
            now=current_ts,
        )
        log_event(
            self.decision_logger,
            "gate",
            guild_id=guild_id,
            channel_id=channel_id,
            reason=decision.reason,
            needs_judgment=decision.needs_judgment,
        )
        if decision.needs_judgment:
            self.policy_engine.record_judgment_attempt(
                guild_id=guild_id,
                channel_id=channel_id,
                now=current_ts,
            )
            persona_profile = self.store.get_persona_profile()
            should_respond = await self.response_judge.should_respond(
                recent_messages=recent_for_judge,
                persona_profile=persona_profile.profile_markdown if persona_profile else None,
                current_author=message.author.display_name,
                current_message=content,
                guild_id=guild_id,
                channel_id=channel_id,
            )
            if not should_respond:
                return
        elif not decision.should_respond:
            return

        try:
            async with message.channel.typing():
                reply = await self._build_reply(
                    message, guild_id, channel_id, content, current_buffer_id
                )
            if matches_sentinel(reply, STAY_QUIET_TOKEN):
                log_event(
                    self.decision_logger,
                    "reply",
                    guild_id=guild_id,
                    channel_id=channel_id,
                    sent=False,
                    length=None,
                )
                return
            reply = reply[: self.settings.max_response_chars]
            sent_message = await message.channel.send(
                reply,
                reference=message,
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            log_event(
                self.decision_logger,
                "reply",
                guild_id=guild_id,
                channel_id=channel_id,
                sent=True,
                length=len(reply),
            )
            self.policy_engine.record_response(
                guild_id=guild_id,
                channel_id=channel_id,
                now=now_ts(),
            )
            self.store.record_bot_message(
                guild_id=guild_id,
                channel_id=channel_id,
                message_id=int(sent_message.id),
                trigger_author_name=message.author.display_name,
                trigger_content=content,
                reply_content=reply,
            )
        except Exception:
            LOGGER.exception("Failed to respond to Discord message")

    async def on_reaction_add(
        self,
        reaction: "discord.Reaction",
        user: "discord.Member | discord.User",
    ) -> None:
        if user.bot or self.user is None:
            return
        message = reaction.message
        if message.author.id != self.user.id:
            return
        self.store.increment_bot_message_reaction(int(message.id))

    async def _build_reply(
        self,
        message: "discord.Message",
        guild_id: int,
        channel_id: int,
        content: str,
        current_buffer_id: int | None = None,
    ) -> str:
        recent = self.store.recent_messages(
            guild_id,
            channel_id,
            limit=self.settings.max_context_messages,
        )
        retrieval_error: str | None = None
        try:
            query_text = self._retrieval_query_text(recent, content, current_buffer_id)
            query_vector = await self.embeddings.embed(query_text)
            retrieved = await self.retriever.search(
                guild_id, query_vector, limit=self.settings.retrieval_result_limit
            )
        except Exception as exc:
            LOGGER.warning("Wiki retrieval failed: %s", exc)
            retrieved = []
            retrieval_error = str(exc)
        filtered = self._filter_retrieved_chunks(retrieved)
        accepted = {id(item) for item in filtered}
        log_event(
            self.decision_logger,
            "retrieval",
            guild_id=guild_id,
            channel_id=channel_id,
            error=retrieval_error,
            candidates=[
                {
                    "heading": item.chunk.heading,
                    "score": item.score,
                    # Derived from the same filter used below, not a
                    # separately reimplemented threshold check, so this
                    # can't silently drift out of sync with what actually
                    # got injected.
                    "injected": id(item) in accepted,
                }
                for item in retrieved
            ],
        )
        retrieved = filtered
        persona_profile = self.store.get_persona_profile()
        tone_profile = self.store.get_tone_profile() if self.settings.tone_learning_enabled else None
        few_shot_examples = [
            (example.trigger_content, example.reply_content)
            for example in self.store.list_approved_examples(guild_id=guild_id, limit=3)
        ]
        messages = build_reply_messages(
            recent_messages=recent,
            wiki_context=format_retrieved_context(retrieved),
            persona_profile=persona_profile.profile_markdown if persona_profile else None,
            tone_descriptor=tone_profile.tone_markdown if tone_profile else None,
            few_shot_examples=few_shot_examples,
            current_author=message.author.display_name,
            current_message=content,
        )
        result = await self.chat.complete(
            messages,
            temperature=self.settings.reply_temperature,
            max_tokens=self.settings.reply_max_tokens,
        )
        return result.content

    def _filter_retrieved_chunks(self, retrieved: list[RetrievedChunk]) -> list[RetrievedChunk]:
        threshold = self.settings.retrieval_score_threshold
        return [item for item in retrieved if item.score >= threshold]

    def _retrieval_query_text(
        self,
        recent: list[BufferedMessage],
        current_message: str,
        current_buffer_id: int | None = None,
    ) -> str:
        """Build the text embedded for Wiki retrieval. A short reactive
        message like "ㅋㅋ" or "ㅇㅇ" embeds to a near-meaningless vector on
        its own, so fold in a bit of recent channel context to give the
        search something to actually match against.

        `recent` was already fetched after the current message was appended
        to the buffer (see on_message), so its last entry is usually the
        current message itself (identified by `current_buffer_id`, the row
        id returned from that append). Drop that entry before folding
        `current_message` back in, or it ends up duplicated in the query —
        and grab one extra candidate up front so dropping it still leaves
        a full window of real context instead of one short."""
        window = self.settings.retrieval_query_context_messages
        if window <= 0:
            context_entries: list[BufferedMessage] = []
        else:
            candidates = recent[-(window + 1) :]
            if candidates and current_buffer_id is not None and candidates[-1].id == current_buffer_id:
                candidates = candidates[:-1]
            context_entries = candidates[-window:]
        context_texts = [entry.content for entry in context_entries if entry.content.strip()]
        context_texts.append(current_message)
        return "\n".join(context_texts)

    def _recent_response_context(
        self,
        guild_id: int,
        channel_id: int,
        *,
        at: int,
    ) -> list[BufferedMessage]:
        limit = max(
            self.settings.response_judge_max_context_messages,
            self.settings.response_context_min_messages,
        )
        recent = self.store.recent_messages(guild_id, channel_id, limit=limit, at=at)
        window_start = at - self.settings.response_context_window_seconds
        return [message for message in recent if message.created_at >= window_start]

    def _has_recent_response_context(self, messages: list[BufferedMessage], *, now: int) -> bool:
        window_start = now - self.settings.response_context_window_seconds
        recent = [message for message in messages if message.created_at >= window_start]
        author_ids = {message.author_id for message in recent}
        return (
            len(recent) >= self.settings.response_context_min_messages
            and len(author_ids) >= self.settings.response_context_min_authors
        )

    async def _summary_loop(self) -> None:
        while True:
            await asyncio.sleep(self.settings.summary_interval_seconds)
            try:
                guild_ids = self.settings.discord_guild_ids or tuple(guild.id for guild in self.guilds)
                for guild_id in guild_ids:
                    await self._summarize_guild(int(guild_id))
                self.store.purge_expired_messages()
                self.store.purge_expired_mutes()
                self.store.purge_expired_bot_messages(
                    ttl_seconds=self.settings.bot_message_log_ttl_seconds
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                LOGGER.exception("Summary loop failed")

    async def _require_bot_owner(self, interaction: "discord.Interaction", action: str) -> bool:
        if self.settings.is_bot_owner(int(interaction.user.id)):
            return True
        await interaction.response.send_message(
            f"봇 소유자만 {action}. `BOT_OWNER_IDS`를 확인해 주세요.",
            ephemeral=True,
        )
        return False

    # The persona and tone profiles are two independent single-row tables
    # (see storage.py) but their /hix persona and /hix tone command bodies
    # were structurally identical copies. These four helpers hold the
    # shared shape; each command supplies only what actually differs
    # (store calls, permission text, response copy).
    async def _profile_edit(
        self,
        interaction: "discord.Interaction",
        *,
        text: str,
        permission_phrase: str,
        save: Callable[[str, int], Any],
        render_text: Callable[[Any], str],
        success_prefix: str,
        audit_action: str,
    ) -> None:
        if not await self._require_bot_owner(interaction, permission_phrase):
            return
        profile = save(text, int(interaction.user.id))
        self.store.append_audit(
            guild_id=int(interaction.guild.id) if interaction.guild else None,
            actor_id=int(interaction.user.id),
            action=audit_action,
            detail=f"length={len(text)}",
        )
        await interaction.response.send_message(
            self._truncate_for_discord(f"{success_prefix}\n\n{render_text(profile)}"),
            ephemeral=True,
        )

    async def _profile_reset(
        self,
        interaction: "discord.Interaction",
        *,
        permission_phrase: str,
        reset: Callable[[], bool],
        success_text: str,
        empty_text: str,
        audit_action: str,
    ) -> None:
        if not await self._require_bot_owner(interaction, permission_phrase):
            return
        deleted = reset()
        self.store.append_audit(
            guild_id=int(interaction.guild.id) if interaction.guild else None,
            actor_id=int(interaction.user.id),
            action=audit_action,
            detail=f"deleted={deleted}",
        )
        await interaction.response.send_message(
            success_text if deleted else empty_text,
            ephemeral=True,
        )

    async def _profile_history(
        self,
        interaction: "discord.Interaction",
        *,
        kind: str,
        permission_phrase: str,
    ) -> None:
        if not await self._require_bot_owner(interaction, permission_phrase):
            return
        await interaction.response.send_message(
            self._format_profile_history(self.store.list_profile_history(kind, limit=10)),
            ephemeral=True,
        )

    async def _profile_rollback(
        self,
        interaction: "discord.Interaction",
        *,
        kind: str,
        history_id: int,
        permission_phrase: str,
        audit_action: str,
    ) -> None:
        if not await self._require_bot_owner(interaction, permission_phrase):
            return
        restored = self.store.rollback_profile(kind, history_id, actor_id=int(interaction.user.id))
        if restored is None:
            await interaction.response.send_message(f"이력 #{history_id}를 찾을 수 없어요.", ephemeral=True)
            return
        self.store.append_audit(
            guild_id=int(interaction.guild.id) if interaction.guild else None,
            actor_id=int(interaction.user.id),
            action=audit_action,
            detail=f"history_id={history_id}",
        )
        await interaction.response.send_message(
            self._truncate_for_discord(f"이력 #{history_id}로 롤백했어요.\n\n{restored}"),
            ephemeral=True,
        )

    async def _summarize_guild(self, guild_id: int) -> None:
        """Summarize each channel separately rather than pooling the whole
        guild into one batch — mixing e.g. a game-recruiting channel and a
        casual chat channel into a single summary blurs both."""
        for channel_id in self.store.list_channels_with_buffered_messages(guild_id):
            await self._summarize_channel(guild_id, channel_id)

    async def _summarize_channel(self, guild_id: int, channel_id: int) -> None:
        messages = self.store.unsummarized_messages(
            guild_id, channel_id, limit=self.settings.summary_batch_limit
        )
        if len(messages) < self.settings.min_summary_messages:
            return
        result = await self.chat.complete(
            build_summary_messages(messages),
            temperature=self.settings.summary_temperature,
            max_tokens=self.settings.summary_max_tokens,
        )
        summary = result.content.strip()
        max_id = max(message.id for message in messages)
        if not matches_sentinel(summary, NO_SUMMARY_TOKEN):
            chunk = self.wiki.append_summary(guild_id, summary, channel_ids={channel_id})
            try:
                await self.indexer.index_chunk(chunk)
            except Exception as exc:
                LOGGER.warning("Wiki index failed: %s", exc)
        try:
            await self.persona_updater.update_from_messages(messages)
        except Exception as exc:
            LOGGER.warning("Persona profile update failed during summary: %s", exc)
        if self.settings.tone_learning_enabled:
            try:
                await self.tone_updater.update_from_messages(messages)
            except Exception as exc:
                LOGGER.warning("Tone profile update failed during summary: %s", exc)
        self.store.mark_summarized(guild_id, channel_id, max_id)

    async def _wiki_delete(self, guild_id: int, target: str) -> tuple[list[str], bool]:
        """Returns (deleted_chunk_ids, vector_delete_ok). The Markdown
        deletion always happens; vector_delete_ok is False if the matching
        Qdrant points couldn't be removed, so the caller can tell the user
        instead of silently reporting success while the vectors are still
        live and searchable."""
        deleted_ids = self.wiki.delete(guild_id, target)
        vector_delete_ok = True
        try:
            await self.indexer.delete_chunks(guild_id, deleted_ids)
        except Exception as exc:
            LOGGER.warning("Wiki vector delete failed: %s", exc)
            vector_delete_ok = False
        return deleted_ids, vector_delete_ok

    async def _wiki_reindex(self, guild_id: int) -> int:
        """Re-embed every chunk in the guild's Wiki and upsert it to
        Qdrant. Summaries are indexed incrementally as they're written
        (see _summarize_guild), so this isn't on the hot path anymore —
        it's a manual recovery lever for when the two stores drift apart
        (a failed index_chunk call, a chunk_id changing after a delete
        rewrites the file, etc.).

        Note: this only upserts chunks that currently exist in the
        Markdown file. It does not delete Qdrant points for chunks that no
        longer exist there — a failed _wiki_delete (see vector_delete_ok)
        leaves an orphaned point that reindexing alone can't clean up."""
        return await self.indexer.reindex_guild(guild_id)

    def _register_commands(self) -> None:
        hix = app_commands.Group(name="hix", description="Hixbot controls")
        wiki = app_commands.Group(name="wiki", description="Server Wiki controls")
        learn = app_commands.Group(name="learn", description="과거 대화 학습")
        persona = app_commands.Group(name="persona", description="전역 Hixbot 성격 프로필")
        tone = app_commands.Group(name="tone", description="전역 Hixbot 학습된 톤")
        examples = app_commands.Group(name="examples", description="Few-shot 예시 후보 관리")

        @hix.command(name="status", description="Show Hixbot component status.")
        async def status(interaction: "discord.Interaction") -> None:
            await interaction.response.defer(ephemeral=True)
            chat_statuses = await self.chat.component_health()
            embed_status = await self.embeddings.health()
            qdrant_status = await self.retriever.health()
            rows = [
                f"Discord: ok ({self.user})",
                *[f"{item.name}: {'ok' if item.ok else 'fail'} - {item.detail}" for item in chat_statuses],
                f"{embed_status.name}: {'ok' if embed_status.ok else 'fail'} - {embed_status.detail}",
                f"{qdrant_status.name}: {'ok' if qdrant_status.ok else 'fail'} - {qdrant_status.detail}",
            ]
            await interaction.followup.send("\n".join(rows), ephemeral=True)

        @hix.command(name="mute", description="Mute Hixbot for this channel or server.")
        @app_commands.default_permissions(manage_guild=True)
        async def mute(
            interaction: "discord.Interaction",
            scope: Literal["channel", "server"],
            duration_minutes: app_commands.Range[int, 1, 1440],
        ) -> None:
            if interaction.guild is None or interaction.channel is None:
                await interaction.response.send_message("서버 채널에서만 사용할 수 있어요.", ephemeral=True)
                return
            channel_id = None if scope == "server" else int(interaction.channel.id)
            self.store.add_mute(int(interaction.guild.id), channel_id, int(duration_minutes) * 60)
            self.store.append_audit(
                guild_id=int(interaction.guild.id),
                actor_id=int(interaction.user.id),
                action="mute",
                detail=f"scope={scope} duration_minutes={duration_minutes}",
            )
            await interaction.response.send_message(
                f"{scope} 범위로 {duration_minutes}분 동안 조용히 있을게요.",
                ephemeral=True,
            )

        @hix.command(name="config", description="Configure Hixbot for this channel.")
        @app_commands.default_permissions(manage_guild=True)
        async def config(
            interaction: "discord.Interaction",
            observe: bool | None = None,
            respond: bool | None = None,
            remember: bool | None = None,
            cooldown_seconds: app_commands.Range[int, 5, 3600] | None = None,
        ) -> None:
            if interaction.guild is None or interaction.channel is None:
                await interaction.response.send_message("서버 채널에서만 사용할 수 있어요.", ephemeral=True)
                return
            policy = self.store.set_channel_policy(
                int(interaction.guild.id),
                int(interaction.channel.id),
                observe_enabled=observe,
                respond_enabled=respond,
                remember_enabled=remember,
                cooldown_seconds=int(cooldown_seconds) if cooldown_seconds is not None else None,
            )
            self.store.append_audit(
                guild_id=int(interaction.guild.id),
                actor_id=int(interaction.user.id),
                action="config",
                detail=str(policy),
            )
            await interaction.response.send_message(
                (
                    "현재 채널 설정: "
                    f"observe={policy.observe_enabled}, "
                    f"respond={policy.respond_enabled}, "
                    f"remember={policy.remember_enabled}, "
                    f"cooldown={policy.cooldown_seconds}s"
                ),
                ephemeral=True,
            )

        @learn.command(name="start", description="서버 전체 과거 대화 학습을 이어서 시작합니다.")
        @app_commands.default_permissions(manage_guild=True)
        async def learn_start(
            interaction: "discord.Interaction",
            batch_messages: app_commands.Range[int, 1, 200] | None = None,
            sleep_seconds: app_commands.Range[int, 0, 3600] | None = None,
            max_messages_per_channel: app_commands.Range[int, 1, 100000] | None = None,
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message("서버에서만 사용할 수 있어요.", ephemeral=True)
                return
            guild_id = int(interaction.guild.id)
            task = self._learn_tasks.get(guild_id)
            if task is not None and not task.done():
                await interaction.response.send_message(
                    self._format_learn_status(guild_id, prefix="이미 학습 작업이 실행 중이에요."),
                    ephemeral=True,
                )
                return

            self.store.start_or_resume_learn_job(guild_id)
            sources, skipped = self._build_learn_sources(interaction.guild)
            self.store.set_learn_skipped_channels(guild_id, skipped)
            if not sources:
                self.store.mark_learn_job_failed(guild_id, "읽을 수 있는 텍스트 채널이 없습니다.")
                await interaction.response.send_message("읽을 수 있는 텍스트 채널이 없어요.", ephemeral=True)
                return

            config = LearnRunConfig(
                batch_messages=int(batch_messages or self.settings.learn_batch_messages),
                sleep_seconds=int(sleep_seconds if sleep_seconds is not None else self.settings.learn_sleep_seconds),
                history_ttl_seconds=self.settings.learn_history_ttl_seconds,
                max_messages_per_channel=(
                    int(max_messages_per_channel) if max_messages_per_channel is not None else None
                ),
                summary_temperature=self.settings.history_learn_temperature,
                summary_max_tokens=self.settings.history_learn_max_tokens,
            )
            runner = LearnRunner(
                store=self.store,
                chat=self.chat,
                wiki=self.wiki,
                indexer=self.indexer,
                config=config,
                persona_updater=self.persona_updater,
                tone_updater=self.tone_updater if self.settings.tone_learning_enabled else None,
            )
            task = asyncio.create_task(runner.run_guild(guild_id, sources))
            task.add_done_callback(lambda done_task, gid=guild_id: self._on_learn_task_done(gid, done_task))
            self._learn_tasks[guild_id] = task
            self.store.append_audit(
                guild_id=guild_id,
                actor_id=int(interaction.user.id),
                action="learn_start",
                detail=(
                    f"batch_messages={config.batch_messages} "
                    f"sleep_seconds={config.sleep_seconds} "
                    f"max_messages_per_channel={config.max_messages_per_channel}"
                ),
            )
            await interaction.response.send_message(
                "과거 대화 학습을 이어서 시작했어요. 이전 cursor 이후부터 천천히 읽습니다.",
                ephemeral=True,
            )

        @learn.command(name="status", description="과거 대화 학습 상태를 확인합니다.")
        @app_commands.default_permissions(manage_guild=True)
        async def learn_status(interaction: "discord.Interaction") -> None:
            if interaction.guild is None:
                await interaction.response.send_message("서버에서만 사용할 수 있어요.", ephemeral=True)
                return
            await interaction.response.send_message(
                self._format_learn_status(int(interaction.guild.id)),
                ephemeral=True,
            )

        @learn.command(name="stop", description="현재 batch 이후 과거 대화 학습을 안전하게 멈춥니다.")
        @app_commands.default_permissions(manage_guild=True)
        async def learn_stop(interaction: "discord.Interaction") -> None:
            if interaction.guild is None:
                await interaction.response.send_message("서버에서만 사용할 수 있어요.", ephemeral=True)
                return
            guild_id = int(interaction.guild.id)
            job = self.store.request_learn_stop(guild_id)
            if job is None or job.status not in {"running", "stop_requested"}:
                await interaction.response.send_message(
                    "실행 중인 과거 대화 학습 작업이 없어요. 저장된 cursor는 그대로 유지됩니다.",
                    ephemeral=True,
                )
                return
            self.store.append_audit(
                guild_id=guild_id,
                actor_id=int(interaction.user.id),
                action="learn_stop",
                detail="stop_requested",
            )
            await interaction.response.send_message(
                "중지 요청을 받았어요. 현재 batch를 정리한 뒤 멈추고, 다음 start는 이어서 시작합니다.",
                ephemeral=True,
            )

        @wiki.command(name="search", description="Search the server Wiki.")
        async def wiki_search(interaction: "discord.Interaction", query: str) -> None:
            if interaction.guild is None:
                await interaction.response.send_message("서버에서만 사용할 수 있어요.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            try:
                vector = await self.embeddings.embed(query)
                results = await self.retriever.search(
                    int(interaction.guild.id), vector, limit=self.settings.retrieval_result_limit
                )
                text = format_retrieved_context(results)
            except Exception as exc:
                LOGGER.warning("Wiki search failed: %s", exc)
                text = "Wiki 검색에 실패했어요. Qdrant/Ollama 상태를 `/hix status`로 확인해 주세요."
            await interaction.followup.send(text, ephemeral=True)

        @wiki.command(name="export", description="Export the server Wiki Markdown file.")
        async def wiki_export(interaction: "discord.Interaction") -> None:
            if interaction.guild is None:
                await interaction.response.send_message("서버에서만 사용할 수 있어요.", ephemeral=True)
                return
            path = self.wiki.export_path(int(interaction.guild.id))
            await interaction.response.send_message(
                "현재 서버 Wiki예요.",
                file=discord.File(path),
                ephemeral=True,
            )

        @wiki.command(name="delete", description="Delete matching Wiki entries and reindex.")
        @app_commands.default_permissions(manage_guild=True)
        async def wiki_delete(interaction: "discord.Interaction", target: str) -> None:
            if interaction.guild is None:
                await interaction.response.send_message("서버에서만 사용할 수 있어요.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            guild_id = int(interaction.guild.id)
            deleted_ids, vector_delete_ok = await self._wiki_delete(guild_id, target)
            self.store.append_audit(
                guild_id=guild_id,
                actor_id=int(interaction.user.id),
                action="wiki_delete",
                detail=f"target={target} deleted={len(deleted_ids)} vector_delete_ok={vector_delete_ok}",
            )
            message = f"{len(deleted_ids)}개 Wiki 항목을 삭제했어요."
            if not vector_delete_ok:
                # /hix wiki reindex only upserts current chunks, it doesn't
                # purge points for chunks that no longer exist — so it
                # can't fix this on its own. Point at status instead of
                # promising a command that won't actually remove the
                # orphaned vector.
                message += (
                    " 다만 검색 인덱스에서는 못 지웠어요 — 지운 항목이 당분간 계속"
                    " 검색·인용될 수 있어요. `/hix status`로 Qdrant 연결을 확인하고,"
                    " 그래도 계속 나타나면 Qdrant에서 직접 정리가 필요해요."
                )
            await interaction.followup.send(message, ephemeral=True)

        @wiki.command(
            name="reindex",
            description="Re-embed the whole server Wiki (recovery tool; use if search results look stale).",
        )
        @app_commands.default_permissions(manage_guild=True)
        async def wiki_reindex(interaction: "discord.Interaction") -> None:
            if interaction.guild is None:
                await interaction.response.send_message("서버에서만 사용할 수 있어요.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            guild_id = int(interaction.guild.id)
            try:
                count = await self._wiki_reindex(guild_id)
            except Exception as exc:
                LOGGER.warning("Wiki reindex failed: %s", exc)
                await interaction.followup.send(
                    "재색인에 실패했어요. Qdrant/Ollama 상태를 `/hix status`로 확인해 주세요.",
                    ephemeral=True,
                )
                return
            self.store.append_audit(
                guild_id=guild_id,
                actor_id=int(interaction.user.id),
                action="wiki_reindex",
                detail=f"chunks={count}",
            )
            await interaction.followup.send(f"Wiki 항목 {count}개를 다시 색인했어요.", ephemeral=True)

        @persona.command(name="status", description="Show the global Hixbot persona profile.")
        async def persona_status(interaction: "discord.Interaction") -> None:
            if not self.settings.is_bot_owner(int(interaction.user.id)):
                await interaction.response.send_message(
                    "봇 소유자만 전역 성격 프로필을 볼 수 있어요. `BOT_OWNER_IDS`를 확인해 주세요.",
                    ephemeral=True,
                )
                return
            profile = self.store.get_persona_profile()
            if profile is None:
                await interaction.response.send_message(
                    "아직 학습된 전역 Hixbot 성격 프로필이 없어요.",
                    ephemeral=True,
                )
                return
            text = (
                f"반영 메시지 수: {profile.message_count}\n"
                f"갱신 시각: {self._format_timestamp(profile.updated_at)}\n\n"
                f"{profile.profile_markdown}"
            )
            await interaction.response.send_message(self._truncate_for_discord(text), ephemeral=True)

        @persona.command(name="reset", description="Reset the global Hixbot persona profile.")
        async def persona_reset(interaction: "discord.Interaction") -> None:
            await self._profile_reset(
                interaction,
                permission_phrase="전역 성격 프로필을 초기화할 수 있어요",
                reset=self.store.reset_persona_profile,
                success_text="전역 Hixbot 성격 프로필을 초기화했어요.",
                empty_text="초기화할 전역 성격 프로필이 없어요.",
                audit_action="persona_reset",
            )

        @persona.command(name="edit", description="Manually overwrite the global Hixbot persona profile.")
        async def persona_edit(interaction: "discord.Interaction", text: str) -> None:
            await self._profile_edit(
                interaction,
                text=text,
                permission_phrase="전역 성격 프로필을 수정할 수 있어요",
                save=lambda t, actor_id: self.store.save_persona_profile(
                    t, message_count_delta=0, source="manual", actor_id=actor_id
                ),
                render_text=lambda profile: profile.profile_markdown,
                success_prefix="전역 성격 프로필을 수동으로 갱신했어요.",
                audit_action="persona_edit",
            )

        @persona.command(name="history", description="List recent global persona profile versions.")
        async def persona_history(interaction: "discord.Interaction") -> None:
            await self._profile_history(
                interaction, kind="persona", permission_phrase="전역 성격 프로필 이력을 볼 수 있어요"
            )

        @persona.command(name="rollback", description="Roll back the global persona profile to a past version.")
        async def persona_rollback(interaction: "discord.Interaction", history_id: int) -> None:
            await self._profile_rollback(
                interaction,
                kind="persona",
                history_id=history_id,
                permission_phrase="전역 성격 프로필을 롤백할 수 있어요",
                audit_action="persona_rollback",
            )

        @tone.command(name="status", description="Show the learned tone descriptor.")
        async def tone_status(interaction: "discord.Interaction") -> None:
            if not await self._require_bot_owner(interaction, "학습된 톤을 볼 수 있어요"):
                return
            profile = self.store.get_tone_profile()
            if profile is None:
                await interaction.response.send_message("아직 학습된 톤이 없어요.", ephemeral=True)
                return
            switch = "켜짐" if self.settings.tone_learning_enabled else "꺼짐 (킬스위치 작동 중, 기본 톤 사용)"
            text = (
                f"톤 학습: {switch}\n"
                f"갱신 시각: {self._format_timestamp(profile.updated_at)}\n\n"
                f"{profile.tone_markdown}"
            )
            await interaction.response.send_message(self._truncate_for_discord(text), ephemeral=True)

        @tone.command(name="edit", description="Manually overwrite the learned tone descriptor.")
        async def tone_edit(interaction: "discord.Interaction", text: str) -> None:
            await self._profile_edit(
                interaction,
                text=text,
                permission_phrase="톤을 수정할 수 있어요",
                save=lambda t, actor_id: self.store.save_tone_profile(t, source="manual", actor_id=actor_id),
                render_text=lambda profile: profile.tone_markdown,
                success_prefix="톤을 수동으로 갱신했어요.",
                audit_action="tone_edit",
            )

        @tone.command(name="reset", description="Reset the learned tone descriptor.")
        async def tone_reset(interaction: "discord.Interaction") -> None:
            await self._profile_reset(
                interaction,
                permission_phrase="톤을 초기화할 수 있어요",
                reset=self.store.reset_tone_profile,
                success_text="학습된 톤을 초기화했어요.",
                empty_text="초기화할 톤이 없어요.",
                audit_action="tone_reset",
            )

        @tone.command(name="history", description="List recent tone descriptor versions.")
        async def tone_history(interaction: "discord.Interaction") -> None:
            await self._profile_history(interaction, kind="tone", permission_phrase="톤 이력을 볼 수 있어요")

        @tone.command(name="rollback", description="Roll back the tone descriptor to a past version.")
        async def tone_rollback(interaction: "discord.Interaction", history_id: int) -> None:
            await self._profile_rollback(
                interaction,
                kind="tone",
                history_id=history_id,
                permission_phrase="톤을 롤백할 수 있어요",
                audit_action="tone_rollback",
            )

        @examples.command(name="list", description="List candidate bot messages for few-shot examples.")
        async def examples_list(interaction: "discord.Interaction") -> None:
            if interaction.guild is None:
                await interaction.response.send_message("서버에서만 사용할 수 있어요.", ephemeral=True)
                return
            if not await self._require_bot_owner(interaction, "예시 후보를 볼 수 있어요"):
                return
            candidates = self.store.list_bot_message_candidates(
                guild_id=int(interaction.guild.id), limit=10
            )
            if not candidates:
                await interaction.response.send_message("후보가 없어요.", ephemeral=True)
                return
            lines = [
                f"#{item.message_id} (반응 {item.reaction_count}) "
                f"{item.trigger_content[:30]} → {item.reply_content[:30]}"
                for item in candidates
            ]
            await interaction.response.send_message(
                self._truncate_for_discord("\n".join(lines)), ephemeral=True
            )

        @examples.command(name="approve", description="Approve a bot message as a few-shot example.")
        async def examples_approve(interaction: "discord.Interaction", message_id: int) -> None:
            if interaction.guild is None:
                await interaction.response.send_message("서버에서만 사용할 수 있어요.", ephemeral=True)
                return
            if not await self._require_bot_owner(interaction, "예시를 승인할 수 있어요"):
                return
            guild_id = int(interaction.guild.id)
            approved = self.store.approve_bot_message_example(message_id, guild_id=guild_id)
            if approved:
                self.store.append_audit(
                    guild_id=guild_id,
                    actor_id=int(interaction.user.id),
                    action="example_approve",
                    detail=f"message_id={message_id}",
                )
            await interaction.response.send_message(
                "예시로 승인했어요." if approved else f"메시지 #{message_id}를 찾을 수 없어요.",
                ephemeral=True,
            )

        @examples.command(name="revoke", description="Revoke a previously approved few-shot example.")
        async def examples_revoke(interaction: "discord.Interaction", message_id: int) -> None:
            if interaction.guild is None:
                await interaction.response.send_message("서버에서만 사용할 수 있어요.", ephemeral=True)
                return
            if not await self._require_bot_owner(interaction, "예시를 취소할 수 있어요"):
                return
            guild_id = int(interaction.guild.id)
            revoked = self.store.revoke_bot_message_example(message_id, guild_id=guild_id)
            if revoked:
                self.store.append_audit(
                    guild_id=guild_id,
                    actor_id=int(interaction.user.id),
                    action="example_revoke",
                    detail=f"message_id={message_id}",
                )
            await interaction.response.send_message(
                "예시 승인을 취소했어요." if revoked else f"메시지 #{message_id}를 찾을 수 없어요.",
                ephemeral=True,
            )

        hix.add_command(wiki)
        hix.add_command(learn)
        hix.add_command(persona)
        hix.add_command(tone)
        hix.add_command(examples)
        self.tree.add_command(hix)

    def _build_learn_sources(self, guild: "discord.Guild") -> tuple[list[LearnChannelSource], int]:
        # Channel order is fixed at (position, id) — the same order the
        # channel list shows in Discord's UI, so it's the least surprising
        # default. ROADMAP.md Phase 2.4 considered making this
        # configurable (prioritize specific channels); without a concrete
        # case for it, adding a priority setting here would be speculative
        # config for a need nobody has yet, so it's deferred until one
        # shows up.
        member = guild.me
        if member is None and self.user is not None:
            member = guild.get_member(self.user.id)
        sources: list[LearnChannelSource] = []
        skipped = 0
        for channel in sorted(guild.text_channels, key=lambda item: (item.position, item.id)):
            if member is None:
                skipped += 1
                continue
            permissions = channel.permissions_for(member)
            if not permissions.view_channel or not permissions.read_message_history:
                skipped += 1
                continue
            sources.append(_DiscordLearnChannelSource(channel))
        return sources, skipped

    def _format_learn_status(self, guild_id: int, *, prefix: str | None = None) -> str:
        job = self.store.get_learn_job(guild_id)
        if job is None:
            return "아직 과거 대화 학습 작업이 없어요. `/hix learn start`로 시작할 수 있습니다."
        channel_count, completed_count, last_cursor = self.store.learn_progress_stats(guild_id)
        lines = []
        if prefix:
            lines.append(prefix)
        lines.extend(
            [
                f"상태: {job.status}",
                f"현재 채널: {job.current_channel_id or '없음'}",
                f"처리 메시지 수: {job.processed_messages}",
                f"작성한 Wiki 요약 수: {job.wiki_summaries}",
                f"건너뛴 채널 수: {job.skipped_channels}",
                f"완료 채널 수: {completed_count}/{channel_count}",
                f"마지막 cursor: {last_cursor or '없음'}",
                f"마지막 오류: {job.last_error or '없음'}",
                "다음 `/hix learn start`는 저장된 cursor 이후부터 이어서 시작합니다.",
            ]
        )
        return "\n".join(lines)

    @staticmethod
    def _format_timestamp(timestamp: int) -> str:
        return datetime.fromtimestamp(timestamp, timezone.utc).replace(microsecond=0).isoformat()

    @staticmethod
    def _truncate_for_discord(text: str, *, limit: int = DISCORD_MESSAGE_CHAR_LIMIT) -> str:
        if len(text) <= limit:
            return text
        return text[: limit - 3] + "..."

    def _format_profile_history(self, entries: list[ProfileHistoryEntry]) -> str:
        if not entries:
            return "저장된 이력이 없어요."
        lines = []
        for entry in entries:
            preview = entry.content[:40].replace("\n", " ")
            lines.append(f"#{entry.id} [{entry.source}] {self._format_timestamp(entry.created_at)} — {preview}...")
        return self._truncate_for_discord("\n".join(lines))

    def _on_learn_task_done(self, guild_id: int, task: asyncio.Task[None]) -> None:
        if self._learn_tasks.get(guild_id) is task:
            self._learn_tasks.pop(guild_id, None)
        if task.cancelled():
            return
        try:
            task.result()
        except Exception:
            LOGGER.exception("Learn task failed for guild %s", guild_id)


class _DiscordLearnChannelSource:
    def __init__(self, channel: "discord.TextChannel") -> None:
        self.channel = channel
        self.id = int(channel.id)
        self.name = channel.name

    async def fetch_messages_after(
        self,
        after_message_id: int | None,
        *,
        limit: int,
    ) -> list[LearnSourceMessage]:
        after = discord.Object(id=after_message_id) if after_message_id is not None else None
        messages: list[LearnSourceMessage] = []
        try:
            async for message in self.channel.history(
                limit=limit,
                after=after,
                oldest_first=True,
            ):
                if message.guild is None:
                    continue
                messages.append(
                    LearnSourceMessage(
                        id=int(message.id),
                        guild_id=int(message.guild.id),
                        channel_id=int(message.channel.id),
                        author_id=int(message.author.id),
                        author_name=message.author.display_name,
                        content=(message.content or "").strip(),
                        created_at=int(message.created_at.timestamp()),
                        author_is_bot=message.author.bot,
                    )
                )
        except (discord.Forbidden, discord.NotFound) as exc:
            raise LearnChannelUnavailable(f"{self.id} 채널을 읽을 수 없습니다: {exc}") from exc
        return messages


async def run_bot() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_env()
    settings.require_token()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    client = HixbotClient(settings)
    await client.start(settings.discord_token)
