from __future__ import annotations

import unittest

from hixbot.bot import HixbotClient
from hixbot.models import ProfileHistoryEntry


class FormatProfileHistoryTests(unittest.TestCase):
    def make_client(self) -> HixbotClient:
        return object.__new__(HixbotClient)

    def test_empty_history_has_a_friendly_message(self) -> None:
        client = self.make_client()
        self.assertEqual(client._format_profile_history([]), "저장된 이력이 없어요.")

    def test_formats_id_source_timestamp_and_preview(self) -> None:
        client = self.make_client()
        entries = [
            ProfileHistoryEntry(
                id=3,
                kind="tone",
                content="- 반말로 짧게\n- 드립은 가볍게",
                source="manual",
                actor_id=999,
                created_at=1700000000,
            )
        ]
        text = client._format_profile_history(entries)
        self.assertIn("#3", text)
        self.assertIn("[manual]", text)
        # Newlines inside the preview must not break the one-line-per-entry
        # format Discord renders this as.
        self.assertNotIn("\n- 드립은", text)
        self.assertIn("반말로 짧게", text)

    def test_multiple_entries_are_one_line_each(self) -> None:
        client = self.make_client()
        entries = [
            ProfileHistoryEntry(id=2, kind="persona", content="b", source="learned", actor_id=None, created_at=200),
            ProfileHistoryEntry(id=1, kind="persona", content="a", source="learned", actor_id=None, created_at=100),
        ]
        text = client._format_profile_history(entries)
        self.assertEqual(len(text.splitlines()), 2)


if __name__ == "__main__":
    unittest.main()
