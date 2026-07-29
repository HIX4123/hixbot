from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from hixbot.bot import HixbotClient
from hixbot.storage import SQLiteStore


class FakeResponse:
    def __init__(self) -> None:
        self.sent: list[tuple[str, bool]] = []

    async def send_message(self, content: str, *, ephemeral: bool = False) -> None:
        self.sent.append((content, ephemeral))


def make_interaction(*, user_id: int = 999) -> SimpleNamespace:
    return SimpleNamespace(
        user=SimpleNamespace(id=user_id),
        guild=None,
        response=FakeResponse(),
    )


class ProfileCommandHelpersTests(unittest.IsolatedAsyncioTestCase):
    def make_client(self, tmp: str, *, is_owner: bool = True) -> HixbotClient:
        client = object.__new__(HixbotClient)
        client.store = SQLiteStore(
            Path(tmp) / "hixbot.sqlite3",
            message_ttl_seconds=60,
            default_cooldown_seconds=45,
        )
        client.settings = SimpleNamespace(is_bot_owner=lambda user_id: is_owner)
        return client

    async def test_profile_edit_persona_saves_and_reports_the_new_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp)
            interaction = make_interaction()
            audit_calls = []
            client.store.append_audit = lambda **kwargs: audit_calls.append(kwargs)

            await HixbotClient._profile_edit(
                client,
                interaction,
                text="새 성격 프로필",
                permission_phrase="테스트할 수 있어요",
                save=lambda t, actor_id: client.store.save_persona_profile(
                    t, message_count_delta=0, source="manual", actor_id=actor_id
                ),
                render_text=lambda profile: profile.profile_markdown,
                success_prefix="갱신했어요.",
                audit_action="persona_edit",
            )

            self.assertEqual(client.store.get_persona_profile().profile_markdown, "새 성격 프로필")
            message, ephemeral = interaction.response.sent[0]
            self.assertIn("새 성격 프로필", message)
            self.assertTrue(ephemeral)
            self.assertEqual(audit_calls[0]["action"], "persona_edit")
            client.store.close()

    async def test_profile_edit_tone_saves_and_reports_the_new_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp)
            interaction = make_interaction()

            await HixbotClient._profile_edit(
                client,
                interaction,
                text="말투 (전반적인 격식 수준)\n- 반말 위주\n리듬\n- 짧고 빠름\n자주 쓰는 반응\n- ㅋㅋ\n피할 것\n- 존댓말",
                permission_phrase="테스트할 수 있어요",
                save=lambda t, actor_id: client.store.save_tone_profile(t, source="manual", actor_id=actor_id),
                render_text=lambda profile: profile.tone_markdown,
                success_prefix="갱신했어요.",
                audit_action="tone_edit",
            )

            self.assertIn("반말 위주", client.store.get_tone_profile().tone_markdown)
            client.store.close()

    async def test_profile_reset_reports_deleted_vs_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp)
            client.store.save_persona_profile("프로필", message_count_delta=1)

            await HixbotClient._profile_reset(
                client,
                make_interaction(),
                permission_phrase="테스트할 수 있어요",
                reset=client.store.reset_persona_profile,
                success_text="초기화했어요.",
                empty_text="초기화할 게 없어요.",
                audit_action="persona_reset",
            )
            self.assertIsNone(client.store.get_persona_profile())

            second = make_interaction()
            await HixbotClient._profile_reset(
                client,
                second,
                permission_phrase="테스트할 수 있어요",
                reset=client.store.reset_persona_profile,
                success_text="초기화했어요.",
                empty_text="초기화할 게 없어요.",
                audit_action="persona_reset",
            )
            self.assertEqual(second.response.sent[0][0], "초기화할 게 없어요.")
            client.store.close()

    async def test_profile_rollback_unknown_history_id_reports_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp)
            interaction = make_interaction()

            await HixbotClient._profile_rollback(
                client,
                interaction,
                kind="persona",
                history_id=9999,
                permission_phrase="테스트할 수 있어요",
                audit_action="persona_rollback",
            )

            self.assertIn("찾을 수 없어요", interaction.response.sent[0][0])
            client.store.close()

    async def test_profile_rollback_restores_a_past_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp)
            client.store.save_persona_profile("첫 버전", message_count_delta=1)
            client.store.save_persona_profile("두번째 버전", message_count_delta=1)
            first_entry = client.store.list_profile_history("persona", limit=10)[-1]

            interaction = make_interaction()
            await HixbotClient._profile_rollback(
                client,
                interaction,
                kind="persona",
                history_id=first_entry.id,
                permission_phrase="테스트할 수 있어요",
                audit_action="persona_rollback",
            )

            self.assertEqual(client.store.get_persona_profile().profile_markdown, "첫 버전")
            self.assertIn("롤백했어요", interaction.response.sent[0][0])
            client.store.close()

    async def test_non_owner_is_denied_and_nothing_is_mutated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self.make_client(tmp, is_owner=False)
            client.store.save_persona_profile("변경되면 안 됨", message_count_delta=1)
            interaction = make_interaction()

            await HixbotClient._profile_reset(
                client,
                interaction,
                permission_phrase="초기화할 수 있어요",
                reset=client.store.reset_persona_profile,
                success_text="초기화했어요.",
                empty_text="초기화할 게 없어요.",
                audit_action="persona_reset",
            )

            self.assertIn("봇 소유자만", interaction.response.sent[0][0])
            self.assertEqual(client.store.get_persona_profile().profile_markdown, "변경되면 안 됨")
            client.store.close()


if __name__ == "__main__":
    unittest.main()
