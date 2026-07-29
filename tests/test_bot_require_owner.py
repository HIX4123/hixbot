from __future__ import annotations

import unittest
from types import SimpleNamespace

from hixbot.bot import HixbotClient


class FakeResponse:
    def __init__(self) -> None:
        self.sent: list[tuple[str, bool]] = []

    async def send_message(self, content: str, *, ephemeral: bool = False) -> None:
        self.sent.append((content, ephemeral))


class RequireBotOwnerTests(unittest.IsolatedAsyncioTestCase):
    def make_client(self, *, owner_ids: tuple[int, ...]) -> HixbotClient:
        client = object.__new__(HixbotClient)
        client.settings = SimpleNamespace(is_bot_owner=lambda user_id: user_id in owner_ids)
        return client

    async def test_owner_passes_without_sending_a_message(self) -> None:
        client = self.make_client(owner_ids=(999,))
        response = FakeResponse()
        interaction = SimpleNamespace(user=SimpleNamespace(id=999), response=response)

        allowed = await HixbotClient._require_bot_owner(client, interaction, "테스트할 수 있어요")

        self.assertTrue(allowed)
        self.assertEqual(response.sent, [])

    async def test_non_owner_is_denied_with_an_ephemeral_message(self) -> None:
        client = self.make_client(owner_ids=(999,))
        response = FakeResponse()
        interaction = SimpleNamespace(user=SimpleNamespace(id=1), response=response)

        allowed = await HixbotClient._require_bot_owner(client, interaction, "테스트할 수 있어요")

        self.assertFalse(allowed)
        self.assertEqual(len(response.sent), 1)
        message, ephemeral = response.sent[0]
        self.assertIn("테스트할 수 있어요", message)
        self.assertIn("BOT_OWNER_IDS", message)
        self.assertTrue(ephemeral)


if __name__ == "__main__":
    unittest.main()
