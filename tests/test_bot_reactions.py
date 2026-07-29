from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch

from hixbot.bot import HixbotClient
from hixbot.storage import SQLiteStore


class BotReactionTests(unittest.IsolatedAsyncioTestCase):
    def make_client(self, tmp: str) -> HixbotClient:
        client = object.__new__(HixbotClient)
        user_patcher = patch.object(
            HixbotClient, "user", new_callable=PropertyMock, return_value=SimpleNamespace(id=999)
        )
        user_patcher.start()
        self.addCleanup(user_patcher.stop)
        client.store = SQLiteStore(
            Path(tmp) / "hixbot.sqlite3", message_ttl_seconds=600, default_cooldown_seconds=45
        )
        self.addCleanup(client.store.close)
        return client

    async def test_reaction_on_bot_message_increments_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp)
            client.store.record_bot_message(
                guild_id=1,
                channel_id=2,
                message_id=1001,
                trigger_author_name="a",
                trigger_content="오늘 뭐하지",
                reply_content="같이 하자",
            )
            reaction = SimpleNamespace(message=SimpleNamespace(id=1001, author=SimpleNamespace(id=999)))
            reactor = SimpleNamespace(bot=False)

            await HixbotClient.on_reaction_add(client, reaction, reactor)

            candidates = client.store.list_bot_message_candidates(guild_id=1)
            self.assertEqual(candidates[0].reaction_count, 1)

    async def test_reaction_from_a_bot_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp)
            client.store.record_bot_message(
                guild_id=1,
                channel_id=2,
                message_id=1001,
                trigger_author_name="a",
                trigger_content="오늘 뭐하지",
                reply_content="같이 하자",
            )
            reaction = SimpleNamespace(message=SimpleNamespace(id=1001, author=SimpleNamespace(id=999)))
            reactor = SimpleNamespace(bot=True)

            await HixbotClient.on_reaction_add(client, reaction, reactor)

            self.assertEqual(client.store.list_bot_message_candidates(guild_id=1)[0].reaction_count, 0)

    async def test_reaction_on_a_non_bot_message_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp)
            reaction = SimpleNamespace(message=SimpleNamespace(id=2002, author=SimpleNamespace(id=111)))
            reactor = SimpleNamespace(bot=False)

            # Should not raise even though nothing is tracked for this message.
            await HixbotClient.on_reaction_add(client, reaction, reactor)

            self.assertEqual(client.store.list_bot_message_candidates(guild_id=1), [])

    async def test_reaction_on_an_untracked_bot_message_is_a_no_op(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp)
            # A message the bot sent before this feature existed, or one
            # sent through a code path that didn't call record_bot_message.
            reaction = SimpleNamespace(message=SimpleNamespace(id=9999, author=SimpleNamespace(id=999)))
            reactor = SimpleNamespace(bot=False)

            await HixbotClient.on_reaction_add(client, reaction, reactor)  # must not raise


if __name__ == "__main__":
    unittest.main()
