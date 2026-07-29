from __future__ import annotations

import logging
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch

from hixbot.bot import HixbotClient
from hixbot.policy import ResponsePolicyEngine
from hixbot.storage import SQLiteStore, now_ts


class FakeTyping:
    async def __aenter__(self):
        return None

    async def __aexit__(self, exc_type, exc, traceback):
        return None


class FakeChannel:
    def __init__(self) -> None:
        self.id = 20
        self.sent: list[str] = []
        self._next_message_id = 9000

    def typing(self):
        return FakeTyping()

    async def send(self, content, **kwargs):
        self.sent.append(content)
        self._next_message_id += 1
        return SimpleNamespace(id=self._next_message_id)


class FakeResponseJudge:
    def __init__(self, result: bool) -> None:
        self.result = result
        self.calls = 0

    async def should_respond(self, **kwargs):
        self.calls += 1
        return self.result


class FakeMessage:
    def __init__(self, *, content: str, channel: FakeChannel) -> None:
        self.guild = SimpleNamespace(id=10)
        self.channel = channel
        self.content = content
        self.author = SimpleNamespace(id=30, display_name="tester", bot=False)
        self.mentions = []
        self.reference = None


class BotResponseFlowTests(unittest.IsolatedAsyncioTestCase):
    def make_store(self, tmp: str) -> SQLiteStore:
        return SQLiteStore(
            Path(tmp) / "hixbot.sqlite3",
            message_ttl_seconds=60,
            default_cooldown_seconds=45,
        )

    def make_client(self, store: SQLiteStore, judge: FakeResponseJudge) -> HixbotClient:
        client = object.__new__(HixbotClient)
        # discord.Client.user is a read-only property when discord.py is
        # installed, so it can't be set as a plain instance attribute.
        user_patcher = patch.object(
            HixbotClient, "user", new_callable=PropertyMock, return_value=SimpleNamespace(id=999)
        )
        user_patcher.start()
        self.addCleanup(user_patcher.stop)
        client.store = store
        client.settings = SimpleNamespace(
            max_response_chars=1800,
            response_context_window_seconds=180,
            response_context_min_messages=3,
            response_context_min_authors=2,
            response_judge_max_context_messages=8,
            response_judge_cooldown_seconds=0,
        )
        client.policy_engine = ResponsePolicyEngine()
        client.response_judge = judge
        client.decision_logger = logging.getLogger("test.decision_log")
        client.reply_calls = 0

        async def fake_build_reply(message, guild_id, channel_id, content, current_buffer_id=None):
            client.reply_calls += 1
            return "응답"

        client._build_reply = fake_build_reply
        return client

    def seed_context(self, store: SQLiteStore) -> None:
        timestamp = now_ts()
        store.append_buffer_message(
            guild_id=10,
            channel_id=20,
            author_id=31,
            author_name="a",
            content="오늘 뭐 할까",
            created_at=timestamp,
        )
        store.append_buffer_message(
            guild_id=10,
            channel_id=20,
            author_id=32,
            author_name="b",
            content="발로 한 판?",
            created_at=timestamp,
        )

    async def test_semantic_candidate_is_not_judged_without_recent_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            channel = FakeChannel()
            judge = FakeResponseJudge(True)
            client = self.make_client(store, judge)

            await HixbotClient.on_message(client, FakeMessage(content="나도 감", channel=channel))

            self.assertEqual(judge.calls, 0)
            self.assertEqual(client.reply_calls, 0)
            self.assertEqual(channel.sent, [])
            store.close()

    async def test_judge_false_stays_quiet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            self.seed_context(store)
            channel = FakeChannel()
            judge = FakeResponseJudge(False)
            client = self.make_client(store, judge)

            await HixbotClient.on_message(client, FakeMessage(content="나도 감", channel=channel))

            self.assertEqual(judge.calls, 1)
            self.assertEqual(client.reply_calls, 0)
            self.assertEqual(channel.sent, [])
            store.close()

    async def test_judge_true_builds_and_sends_reply(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            self.seed_context(store)
            channel = FakeChannel()
            judge = FakeResponseJudge(True)
            client = self.make_client(store, judge)

            discord_stub = SimpleNamespace(
                AllowedMentions=SimpleNamespace(none=lambda: None)
            )
            with patch("hixbot.bot.discord", discord_stub):
                await HixbotClient.on_message(client, FakeMessage(content="나도 감", channel=channel))

            self.assertEqual(judge.calls, 1)
            self.assertEqual(client.reply_calls, 1)
            self.assertEqual(channel.sent, ["응답"])
            store.close()


if __name__ == "__main__":
    unittest.main()
