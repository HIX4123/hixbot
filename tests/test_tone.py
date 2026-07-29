from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hixbot.models import BufferedMessage, ChatResult
from hixbot.storage import SQLiteStore
from hixbot.tone import ToneProfileUpdater, mentions_specific_person, validate_tone_format


class FakeChat:
    def __init__(self, content: str) -> None:
        self.content = content
        self.calls = 0
        self.last_temperature: float | None = None
        self.last_max_tokens: int | None = None

    async def complete(self, messages, *, temperature=0.8, max_tokens=512):
        self.calls += 1
        self.last_temperature = temperature
        self.last_max_tokens = max_tokens
        return ChatResult(provider="fake", content=self.content)


VALID_TONE = """말투
- 반말로 편하게, 존댓말은 거의 안 씀
- 짧은 감탄사와 밈 표현을 섞어서 씀
리듬
- 짧고 빠른 문장 위주
자주 쓰는 반응
- ㅋㅋ, ㄹㅇ 자주 씀
피할 것
- 진지한 훈계조
- 지나치게 격식 있는 문장"""


class ValidateToneFormatTests(unittest.TestCase):
    def test_accepts_five_to_eight_short_bullets(self) -> None:
        self.assertTrue(validate_tone_format(VALID_TONE))

    def test_rejects_too_few_bullets(self) -> None:
        text = "말투\n- 반말\n리듬\n- 짧게"
        self.assertFalse(validate_tone_format(text))

    def test_rejects_too_many_bullets(self) -> None:
        bullets = "\n".join(f"- 항목 {i}" for i in range(10))
        self.assertFalse(validate_tone_format(bullets))

    def test_rejects_a_bullet_over_the_length_limit(self) -> None:
        long_bullet = "- " + "가" * 61
        text = "\n".join([long_bullet] * 5)
        self.assertFalse(validate_tone_format(text))

    def test_accepts_bullet_exactly_at_the_length_limit(self) -> None:
        bullet = "- " + "가" * 60
        text = "\n".join([bullet] * 5)
        self.assertTrue(validate_tone_format(text))


class MentionsSpecificPersonTests(unittest.TestCase):
    def test_flags_when_generated_text_repeats_an_author_name(self) -> None:
        text = "말투\n- 철수처럼 장난스럽게 말함"
        self.assertTrue(mentions_specific_person(text, ["철수", "영희"]))

    def test_case_insensitive(self) -> None:
        text = "- Talk like ALICE"
        self.assertTrue(mentions_specific_person(text, ["alice"]))

    def test_does_not_flag_unrelated_text(self) -> None:
        text = VALID_TONE
        self.assertFalse(mentions_specific_person(text, ["철수", "영희"]))

    def test_ignores_blank_author_names(self) -> None:
        self.assertFalse(mentions_specific_person(VALID_TONE, [""]))


class ToneProfileUpdaterTests(unittest.IsolatedAsyncioTestCase):
    def make_store(self, tmp: str) -> SQLiteStore:
        return SQLiteStore(
            Path(tmp) / "hixbot.sqlite3",
            message_ttl_seconds=10,
            default_cooldown_seconds=45,
        )

    def make_messages(self, author_name: str = "tester") -> list[BufferedMessage]:
        return [
            BufferedMessage(
                id=1,
                guild_id=10,
                channel_id=20,
                author_id=30,
                author_name=author_name,
                content="오늘도 억까 레전드 ㄱㄱ",
                created_at=1000,
            )
        ]

    async def test_saves_a_valid_tone_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            updater = ToneProfileUpdater(store=store, chat=FakeChat(VALID_TONE))
            updated = await updater.update_from_messages(self.make_messages())
            self.assertTrue(updated)
            self.assertEqual(store.get_tone_profile().tone_markdown, VALID_TONE)
            store.close()

    async def test_no_update_marker_does_not_save(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            updater = ToneProfileUpdater(store=store, chat=FakeChat("NO_TONE_UPDATE"))
            updated = await updater.update_from_messages(self.make_messages())
            self.assertFalse(updated)
            self.assertIsNone(store.get_tone_profile())
            store.close()

    async def test_rejects_output_that_names_a_batch_author(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            tainted = VALID_TONE.replace("반말로 편하게", "tester처럼 말함")
            updater = ToneProfileUpdater(store=store, chat=FakeChat(tainted))
            updated = await updater.update_from_messages(self.make_messages(author_name="tester"))
            self.assertFalse(updated)
            self.assertIsNone(store.get_tone_profile())
            store.close()

    async def test_rejects_malformed_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            updater = ToneProfileUpdater(store=store, chat=FakeChat("그냥 산문으로 답함"))
            updated = await updater.update_from_messages(self.make_messages())
            self.assertFalse(updated)
            self.assertIsNone(store.get_tone_profile())
            store.close()

    async def test_empty_batch_is_a_no_op(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            chat = FakeChat(VALID_TONE)
            updater = ToneProfileUpdater(store=store, chat=chat)
            updated = await updater.update_from_messages([])
            self.assertFalse(updated)
            self.assertEqual(chat.calls, 0)
            store.close()

    async def test_uses_configured_temperature_and_max_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            chat = FakeChat(VALID_TONE)
            updater = ToneProfileUpdater(store=store, chat=chat, temperature=0.1, max_tokens=200)
            await updater.update_from_messages(self.make_messages())
            self.assertEqual(chat.last_temperature, 0.1)
            self.assertEqual(chat.last_max_tokens, 200)
            store.close()

    async def test_defaults_match_previous_hardcoded_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            chat = FakeChat(VALID_TONE)
            updater = ToneProfileUpdater(store=store, chat=chat)
            await updater.update_from_messages(self.make_messages())
            self.assertEqual(chat.last_temperature, 0.4)
            self.assertEqual(chat.last_max_tokens, 400)
            store.close()


if __name__ == "__main__":
    unittest.main()
