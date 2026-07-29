from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from hixbot.bot import HixbotClient
from hixbot.models import ChatResult, WikiChunk
from hixbot.storage import SQLiteStore


class NoSummaryChat:
    async def complete(self, messages, *, temperature=0.8, max_tokens=512):
        return ChatResult(provider="fake", content="NO_SUMMARY")


class SummaryChat:
    async def complete(self, messages, *, temperature=0.8, max_tokens=512):
        return ChatResult(provider="fake", content="오늘의 요약")


class FakeWiki:
    def __init__(self) -> None:
        self.calls = 0
        self.appended: list[str] = []

    def append_summary(self, guild_id, summary, *, channel_ids):
        self.calls += 1
        self.appended.append(summary)
        return WikiChunk(id="chunk-1", guild_id=guild_id, heading="h", text=summary, path="p")


class FakeIndexer:
    def __init__(self) -> None:
        self.index_chunk_calls: list[WikiChunk] = []
        self.reindex_guild_calls = 0

    async def reindex_guild(self, guild_id):
        self.reindex_guild_calls += 1
        return 0

    async def index_chunk(self, chunk):
        self.index_chunk_calls.append(chunk)
        return 1


class FakePersonaUpdater:
    def __init__(self) -> None:
        self.calls = 0
        self.message_ids: list[list[int]] = []

    async def update_from_messages(self, messages):
        self.calls += 1
        self.message_ids.append([message.id for message in messages])
        return True


class FakeToneUpdater:
    def __init__(self) -> None:
        self.calls = 0

    async def update_from_messages(self, messages):
        self.calls += 1
        return True


class BotSummaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_summary_batch_updates_persona_even_without_wiki_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteStore(
                Path(tmp) / "hixbot.sqlite3",
                message_ttl_seconds=60,
                default_cooldown_seconds=45,
            )
            first = store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=3,
                author_name="a",
                content="ㄱㄱ?",
            )
            second = store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=4,
                author_name="b",
                content="억까 레전드",
            )
            client = object.__new__(HixbotClient)
            client.store = store
            client.settings = SimpleNamespace(min_summary_messages=2, tone_learning_enabled=True, summary_temperature=0.3, summary_max_tokens=700, summary_batch_limit=80)
            client.chat = NoSummaryChat()
            client.wiki = FakeWiki()
            client.indexer = FakeIndexer()
            client.persona_updater = FakePersonaUpdater()
            client.tone_updater = FakeToneUpdater()

            await HixbotClient._summarize_guild(client, 1)

            self.assertEqual(client.persona_updater.calls, 1)
            self.assertEqual(client.persona_updater.message_ids, [[first, second]])
            self.assertEqual(client.tone_updater.calls, 1)
            self.assertEqual(client.wiki.calls, 0)
            self.assertEqual(store.unsummarized_messages(1, 2), [])
            store.close()

    async def test_tone_updater_is_skipped_when_tone_learning_disabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteStore(
                Path(tmp) / "hixbot.sqlite3",
                message_ttl_seconds=60,
                default_cooldown_seconds=45,
            )
            store.append_buffer_message(
                guild_id=1, channel_id=2, author_id=3, author_name="a", content="ㄱㄱ?"
            )
            store.append_buffer_message(
                guild_id=1, channel_id=2, author_id=4, author_name="b", content="억까 레전드"
            )
            client = object.__new__(HixbotClient)
            client.store = store
            client.settings = SimpleNamespace(min_summary_messages=2, tone_learning_enabled=False, summary_temperature=0.3, summary_max_tokens=700, summary_batch_limit=80)
            client.chat = NoSummaryChat()
            client.wiki = FakeWiki()
            client.indexer = FakeIndexer()
            client.persona_updater = FakePersonaUpdater()
            client.tone_updater = FakeToneUpdater()

            await HixbotClient._summarize_guild(client, 1)

            self.assertEqual(client.persona_updater.calls, 1)
            self.assertEqual(client.tone_updater.calls, 0)
            store.close()

    async def test_summary_batch_indexes_only_the_new_chunk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteStore(
                Path(tmp) / "hixbot.sqlite3",
                message_ttl_seconds=60,
                default_cooldown_seconds=45,
            )
            store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=3,
                author_name="a",
                content="오늘 발로란트 파티 했다",
            )
            store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=4,
                author_name="b",
                content="다음에 또 하자",
            )
            client = object.__new__(HixbotClient)
            client.store = store
            client.settings = SimpleNamespace(min_summary_messages=2, tone_learning_enabled=True, summary_temperature=0.3, summary_max_tokens=700, summary_batch_limit=80)
            client.chat = SummaryChat()
            client.wiki = FakeWiki()
            client.indexer = FakeIndexer()
            client.persona_updater = FakePersonaUpdater()
            client.tone_updater = FakeToneUpdater()

            await HixbotClient._summarize_guild(client, 1)

            # A single summary batch should only embed/upsert the one new
            # chunk it just wrote, not re-embed the entire guild Wiki.
            self.assertEqual(client.wiki.calls, 1)
            self.assertEqual(len(client.indexer.index_chunk_calls), 1)
            self.assertEqual(client.indexer.index_chunk_calls[0].text, "오늘의 요약")
            self.assertEqual(client.indexer.reindex_guild_calls, 0)
            store.close()

    async def test_channels_are_summarized_separately_without_mixing_transcripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteStore(
                Path(tmp) / "hixbot.sqlite3",
                message_ttl_seconds=60,
                default_cooldown_seconds=45,
            )
            store.append_buffer_message(
                guild_id=1, channel_id=10, author_id=1, author_name="a", content="게임방 메시지 1"
            )
            store.append_buffer_message(
                guild_id=1, channel_id=10, author_id=1, author_name="a", content="게임방 메시지 2"
            )
            store.append_buffer_message(
                guild_id=1, channel_id=20, author_id=2, author_name="b", content="잡담방 메시지 1"
            )
            store.append_buffer_message(
                guild_id=1, channel_id=20, author_id=2, author_name="b", content="잡담방 메시지 2"
            )

            class RecordingChat:
                def __init__(self) -> None:
                    self.transcripts: list[str] = []

                async def complete(self, messages, *, temperature=0.8, max_tokens=512):
                    self.transcripts.append(messages[1].content)
                    return ChatResult(provider="fake", content="요약")

            client = object.__new__(HixbotClient)
            client.store = store
            client.settings = SimpleNamespace(min_summary_messages=2, tone_learning_enabled=True, summary_temperature=0.3, summary_max_tokens=700, summary_batch_limit=80)
            client.chat = RecordingChat()
            client.wiki = FakeWiki()
            client.indexer = FakeIndexer()
            client.persona_updater = FakePersonaUpdater()
            client.tone_updater = FakeToneUpdater()

            await HixbotClient._summarize_guild(client, 1)

            self.assertEqual(client.wiki.calls, 2)
            self.assertEqual(len(client.chat.transcripts), 2)
            for transcript in client.chat.transcripts:
                self.assertTrue(
                    ("게임방" in transcript) != ("잡담방" in transcript),
                    "each summary call must see only one channel's messages",
                )
            # Each channel's watermark must advance independently.
            self.assertEqual(store.unsummarized_messages(1, 10), [])
            self.assertEqual(store.unsummarized_messages(1, 20), [])
            store.close()


if __name__ == "__main__":
    unittest.main()
