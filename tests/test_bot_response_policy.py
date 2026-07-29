from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch

import hixbot.bot as bot_module
from hixbot.bot import HixbotClient
from hixbot.models import ChatResult, RetrievedChunk, WikiChunk
from hixbot.policy import ResponsePolicyEngine
from hixbot.storage import SQLiteStore, now_ts


class FakeChat:
    def __init__(self) -> None:
        self.calls = 0
        self.last_messages = None

    async def complete(self, messages, *, temperature=0.8, max_tokens=512):
        self.calls += 1
        self.last_messages = messages
        return ChatResult(provider="fake", content="짧게 끼어들기")


class FakeEmbeddings:
    async def embed(self, text):
        return [0.1]


class FakeRetriever:
    async def search(self, guild_id, query_vector, limit=5):
        return []


class FailingRetriever:
    async def search(self, guild_id, query_vector, limit=5):
        raise RuntimeError("qdrant unreachable")


class ScoredRetriever:
    def __init__(self, results: list) -> None:
        self.results = results

    async def search(self, guild_id, query_vector, limit=5):
        return self.results


class FakeResponseJudge:
    def __init__(self, result: bool) -> None:
        self.result = result
        self.calls = 0

    async def should_respond(self, **kwargs):
        self.calls += 1
        return self.result


class CapturingLogger:
    def __init__(self) -> None:
        self.records: list[str] = []

    def info(self, msg, *args, **kwargs) -> None:
        self.records.append(msg)

    def events(self) -> list[dict]:
        return [json.loads(record) for record in self.records]


class FakeTyping:
    async def __aenter__(self):
        return None

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakeChannel:
    def __init__(self, channel_id: int) -> None:
        self.id = channel_id
        self.sent: list[str] = []
        self._next_message_id = 9000

    def typing(self):
        return FakeTyping()

    async def send(self, content, **kwargs):
        self.sent.append(content)
        self._next_message_id += 1
        return SimpleNamespace(id=self._next_message_id)


def make_message(
    *,
    content: str,
    channel: FakeChannel,
    author_id: int = 10,
    mentions: list[object] | None = None,
):
    return SimpleNamespace(
        guild=SimpleNamespace(id=1),
        channel=channel,
        author=SimpleNamespace(id=author_id, bot=False, display_name=f"user-{author_id}"),
        content=content,
        mentions=mentions or [],
        reference=None,
    )


class BotResponsePolicyTests(unittest.IsolatedAsyncioTestCase):
    def make_client(self, tmp: str, *, judge_result: bool) -> HixbotClient:
        client = object.__new__(HixbotClient)
        client.settings = SimpleNamespace(
            max_context_messages=20,
            max_response_chars=1800,
            response_context_window_seconds=180,
            response_context_min_messages=3,
            response_context_min_authors=2,
            response_judge_max_context_messages=8,
            response_judge_cooldown_seconds=0,
            retrieval_score_threshold=0.5,
            retrieval_query_context_messages=3,
            retrieval_result_limit=5,
            tone_learning_enabled=True,
            reply_temperature=0.8,
            reply_max_tokens=512,
        )
        client.store = SQLiteStore(
            Path(tmp) / "hixbot.sqlite3",
            message_ttl_seconds=600,
            default_cooldown_seconds=45,
        )
        # discord.Client.user is a read-only property when discord.py is
        # installed, so it can't be set as a plain instance attribute.
        user_patcher = patch.object(
            HixbotClient, "user", new_callable=PropertyMock, return_value=SimpleNamespace(id=999)
        )
        user_patcher.start()
        self.addCleanup(user_patcher.stop)
        client.chat = FakeChat()
        client.embeddings = FakeEmbeddings()
        client.retriever = FakeRetriever()
        client.response_judge = FakeResponseJudge(judge_result)
        client.policy_engine = ResponsePolicyEngine()
        client.decision_logger = CapturingLogger()
        return client

    async def test_non_candidate_does_not_call_judge_or_reply_model(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp, judge_result=True)
            channel = FakeChannel(2)
            message = make_message(content="혼잣말", channel=channel)

            await HixbotClient.on_message(client, message)

            self.assertEqual(client.response_judge.calls, 0)
            self.assertEqual(client.chat.calls, 0)
            self.assertEqual(channel.sent, [])
            gate_events = [e for e in client.decision_logger.events() if e["event"] == "gate"]
            self.assertEqual(len(gate_events), 1)
            self.assertEqual(gate_events[0]["reason"], "not enough recent context")
            self.assertFalse(gate_events[0]["needs_judgment"])
            client.store.close()

    async def test_semantic_candidate_responds_when_judge_allows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp, judge_result=True)
            channel = FakeChannel(2)
            timestamp = now_ts()
            client.store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=20,
                author_name="user-20",
                content="오늘 뭐 하지?",
                created_at=timestamp,
            )
            client.store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=21,
                author_name="user-21",
                content="가볍게 한 판?",
                created_at=timestamp,
            )
            message = make_message(content="그럼 뭐 할까", channel=channel, author_id=22)

            with patch.object(
                bot_module,
                "discord",
                SimpleNamespace(AllowedMentions=SimpleNamespace(none=lambda: None)),
            ):
                await HixbotClient.on_message(client, message)

            self.assertEqual(client.response_judge.calls, 1)
            self.assertEqual(client.chat.calls, 1)
            self.assertEqual(channel.sent, ["짧게 끼어들기"])
            events = client.decision_logger.events()
            gate_events = [e for e in events if e["event"] == "gate"]
            self.assertEqual(gate_events[0]["reason"], "semantic judgment")
            self.assertTrue(gate_events[0]["needs_judgment"])
            retrieval_events = [e for e in events if e["event"] == "retrieval"]
            self.assertEqual(len(retrieval_events), 1)
            self.assertEqual(retrieval_events[0]["candidates"], [])
            self.assertIsNone(retrieval_events[0]["error"])
            reply_events = [e for e in events if e["event"] == "reply"]
            self.assertEqual(reply_events, [{"event": "reply", "guild_id": 1, "channel_id": 2, "sent": True, "length": 7}])
            candidates = client.store.list_bot_message_candidates(guild_id=1)
            self.assertEqual(len(candidates), 1)
            self.assertEqual(candidates[0].trigger_content, "그럼 뭐 할까")
            self.assertEqual(candidates[0].reply_content, "짧게 끼어들기")
            client.store.close()

    async def test_stay_quiet_reply_is_logged_but_not_sent_or_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp, judge_result=True)
            # FakeChat always returns a fixed string; swap in one that
            # matches the stay-quiet sentinel for this test.
            async def fake_complete(messages, *, temperature=0.8, max_tokens=512):
                client.chat.calls += 1
                client.chat.last_messages = messages
                return ChatResult(provider="fake", content="[stay quiet]")

            client.chat.complete = fake_complete
            channel = FakeChannel(2)
            client.store.append_buffer_message(
                guild_id=1, channel_id=2, author_id=20, author_name="a", content="오늘 뭐 하지?"
            )
            client.store.append_buffer_message(
                guild_id=1, channel_id=2, author_id=21, author_name="b", content="가볍게 한 판?"
            )
            message = make_message(content="그럼 뭐 할까", channel=channel, author_id=22)

            with patch.object(
                bot_module, "discord", SimpleNamespace(AllowedMentions=SimpleNamespace(none=lambda: None))
            ):
                await HixbotClient.on_message(client, message)

            self.assertEqual(channel.sent, [])
            reply_events = [e for e in client.decision_logger.events() if e["event"] == "reply"]
            self.assertEqual(reply_events, [{"event": "reply", "guild_id": 1, "channel_id": 2, "sent": False, "length": None}])
            self.assertEqual(client.store.list_bot_message_candidates(guild_id=1), [])
            client.store.close()

    async def test_learned_tone_is_used_in_the_reply_prompt_when_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp, judge_result=True)
            client.store.save_tone_profile("- 반말로 짧게 드립친다")
            client.store.append_buffer_message(
                guild_id=1, channel_id=2, author_id=20, author_name="a", content="오늘 뭐 하지?"
            )
            client.store.append_buffer_message(
                guild_id=1, channel_id=2, author_id=21, author_name="b", content="가볍게 한 판?"
            )
            message = make_message(content="그럼 뭐 할까", channel=FakeChannel(2), author_id=22)

            with patch.object(
                bot_module, "discord", SimpleNamespace(AllowedMentions=SimpleNamespace(none=lambda: None))
            ):
                await HixbotClient.on_message(client, message)

            system_prompt = client.chat.last_messages[0].content
            self.assertIn("반말로 짧게 드립친다", system_prompt)
            client.store.close()

    async def test_learned_tone_is_ignored_when_tone_learning_disabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp, judge_result=True)
            client.settings.tone_learning_enabled = False
            client.store.save_tone_profile("- 반말로 짧게 드립친다")
            client.store.append_buffer_message(
                guild_id=1, channel_id=2, author_id=20, author_name="a", content="오늘 뭐 하지?"
            )
            client.store.append_buffer_message(
                guild_id=1, channel_id=2, author_id=21, author_name="b", content="가볍게 한 판?"
            )
            message = make_message(content="그럼 뭐 할까", channel=FakeChannel(2), author_id=22)

            with patch.object(
                bot_module, "discord", SimpleNamespace(AllowedMentions=SimpleNamespace(none=lambda: None))
            ):
                await HixbotClient.on_message(client, message)

            system_prompt = client.chat.last_messages[0].content
            # The kill switch must win even though a learned tone is
            # sitting in storage — this is what makes it an actual kill
            # switch and not just "stop learning from now on."
            self.assertNotIn("반말로 짧게 드립친다", system_prompt)
            client.store.close()

    async def test_approved_example_from_another_guild_does_not_leak_into_this_reply(self) -> None:
        # Regression test for a real privacy bug: list_approved_examples
        # used to have no guild_id filter at all, so an example approved
        # in one server (raw trigger message included) would be injected
        # into every other server's reply prompt.
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp, judge_result=True)
            client.store.record_bot_message(
                guild_id=999,
                channel_id=1,
                message_id=5001,
                trigger_author_name="other-guild-user",
                trigger_content="다른 서버 전용 비밀 메시지",
                reply_content="다른 서버 전용 답변",
            )
            client.store.approve_bot_message_example(5001, guild_id=999)
            client.store.append_buffer_message(
                guild_id=1, channel_id=2, author_id=20, author_name="a", content="오늘 뭐 하지?"
            )
            client.store.append_buffer_message(
                guild_id=1, channel_id=2, author_id=21, author_name="b", content="가볍게 한 판?"
            )
            message = make_message(content="그럼 뭐 할까", channel=FakeChannel(2), author_id=22)

            with patch.object(
                bot_module, "discord", SimpleNamespace(AllowedMentions=SimpleNamespace(none=lambda: None))
            ):
                await HixbotClient.on_message(client, message)

            sent_contents = [turn.content for turn in client.chat.last_messages]
            self.assertNotIn("다른 서버 전용 비밀 메시지", "\n".join(sent_contents))
            self.assertNotIn("다른 서버 전용 답변", "\n".join(sent_contents))
            client.store.close()

    async def test_logged_injected_flag_matches_the_actual_filter_result(self) -> None:
        # The "injected" flag in the retrieval log must come from the same
        # filter that decides what actually goes into the prompt, not a
        # second, independently reimplemented threshold check that could
        # silently drift out of sync with it.
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp, judge_result=True)
            above = RetrievedChunk(
                chunk=WikiChunk(id="a", guild_id=1, heading="발로란트 파티", text="t", path="p"),
                score=0.9,
            )
            below = RetrievedChunk(
                chunk=WikiChunk(id="b", guild_id=1, heading="무관한 내용", text="t", path="p"),
                score=0.2,
            )
            client.retriever = ScoredRetriever([above, below])
            channel = FakeChannel(2)
            timestamp = now_ts()
            client.store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=20,
                author_name="user-20",
                content="오늘 뭐 하지?",
                created_at=timestamp,
            )
            client.store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=21,
                author_name="user-21",
                content="가볍게 한 판?",
                created_at=timestamp,
            )
            message = make_message(content="그럼 뭐 할까", channel=channel, author_id=22)

            with patch.object(
                bot_module,
                "discord",
                SimpleNamespace(AllowedMentions=SimpleNamespace(none=lambda: None)),
            ):
                await HixbotClient.on_message(client, message)

            retrieval_events = [
                e for e in client.decision_logger.events() if e["event"] == "retrieval"
            ]
            candidates = retrieval_events[0]["candidates"]
            self.assertEqual(
                candidates,
                [
                    {"heading": "발로란트 파티", "score": 0.9, "injected": True},
                    {"heading": "무관한 내용", "score": 0.2, "injected": False},
                ],
            )
            client.store.close()

    async def test_retrieval_failure_is_logged_distinctly_from_no_results(self) -> None:
        # An empty Wiki and a downed Qdrant should not look identical in
        # the decision log — otherwise Phase 2 tuning can't tell "nothing
        # relevant" apart from "retrieval was broken during this message."
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp, judge_result=True)
            client.retriever = FailingRetriever()
            channel = FakeChannel(2)
            timestamp = now_ts()
            client.store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=20,
                author_name="user-20",
                content="오늘 뭐 하지?",
                created_at=timestamp,
            )
            client.store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=21,
                author_name="user-21",
                content="가볍게 한 판?",
                created_at=timestamp,
            )
            message = make_message(content="그럼 뭐 할까", channel=channel, author_id=22)

            with patch.object(
                bot_module,
                "discord",
                SimpleNamespace(AllowedMentions=SimpleNamespace(none=lambda: None)),
            ):
                await HixbotClient.on_message(client, message)

            retrieval_events = [
                e for e in client.decision_logger.events() if e["event"] == "retrieval"
            ]
            self.assertEqual(len(retrieval_events), 1)
            self.assertEqual(retrieval_events[0]["candidates"], [])
            self.assertIn("qdrant unreachable", retrieval_events[0]["error"])
            # The bot should still reply even though Wiki retrieval failed.
            self.assertEqual(channel.sent, ["짧게 끼어들기"])
            client.store.close()

    async def test_semantic_candidate_stays_quiet_when_judge_rejects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp, judge_result=False)
            channel = FakeChannel(2)
            timestamp = now_ts()
            client.store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=20,
                author_name="user-20",
                content="오늘 뭐 하지?",
                created_at=timestamp,
            )
            client.store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=21,
                author_name="user-21",
                content="가볍게 한 판?",
                created_at=timestamp,
            )
            message = make_message(content="그럼 뭐 할까", channel=channel, author_id=22)

            await HixbotClient.on_message(client, message)

            self.assertEqual(client.response_judge.calls, 1)
            self.assertEqual(client.chat.calls, 0)
            self.assertEqual(channel.sent, [])
            client.store.close()


if __name__ == "__main__":
    unittest.main()
