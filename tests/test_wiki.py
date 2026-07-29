from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hixbot.models import RetrievedChunk, WikiChunk
from hixbot.wiki import DISCORD_MESSAGE_CHAR_LIMIT, WikiManager, format_retrieved_context


class WikiManagerTests(unittest.TestCase):
    def test_append_chunks_and_delete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wiki = WikiManager(Path(tmp))
            chunk = wiki.append_summary(
                123,
                "오늘은 발로란트 파티 이야기가 많았다.",
                channel_ids={10, 20},
            )
            chunks = wiki.chunks(123)
            self.assertEqual(len(chunks), 1)
            self.assertEqual(chunks[0].id, chunk.id)
            deleted = wiki.delete(123, chunk.id)
            self.assertEqual(deleted, [chunk.id])
            self.assertEqual(wiki.chunks(123), [])

    def test_format_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wiki = WikiManager(Path(tmp))
            chunk = wiki.append_summary(1, "게임 취향은 협동 게임 쪽이다.", channel_ids={2})
            text = format_retrieved_context([RetrievedChunk(chunk=chunk, score=0.8)])
            self.assertIn("score=0.80", text)
            self.assertIn("협동 게임", text)

    def test_default_max_chars_matches_the_shared_discord_limit(self) -> None:
        # Locks the default to the single shared constant so it can't
        # silently drift back into its own hardcoded number.
        chunk = WikiChunk(id="x", guild_id=1, heading="h", text="가" * (DISCORD_MESSAGE_CHAR_LIMIT + 100), path="p")
        text = format_retrieved_context([RetrievedChunk(chunk=chunk, score=0.5)])
        excerpt = text.split("]\n", 1)[1]
        self.assertEqual(len(excerpt), DISCORD_MESSAGE_CHAR_LIMIT)
        self.assertTrue(excerpt.endswith("..."))

    def test_summary_text_with_an_embedded_heading_line_does_not_split_the_chunk(self) -> None:
        # A stray "## " line inside LLM-generated summary text would
        # otherwise be mistaken for a second chunk boundary when the file
        # is re-parsed by chunks()/delete().
        with tempfile.TemporaryDirectory() as tmp:
            wiki = WikiManager(Path(tmp))
            summary = "발로란트 얘기가 많았다.\n## 이건 원래 요약문 안에 있던 줄\n남은 내용도 있다."
            chunk = wiki.append_summary(123, summary, channel_ids={10})

            chunks = wiki.chunks(123)
            self.assertEqual(len(chunks), 1)
            self.assertEqual(chunks[0].id, chunk.id)
            self.assertIn("### 이건 원래 요약문 안에 있던 줄", chunks[0].text)
            self.assertIn("남은 내용도 있다.", chunks[0].text)

    def test_embedded_heading_line_survives_delete_of_the_real_chunk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wiki = WikiManager(Path(tmp))
            summary = "본문\n## 가짜 경계처럼 보이는 줄"
            chunk = wiki.append_summary(123, summary, channel_ids={10})
            deleted = wiki.delete(123, chunk.id)
            self.assertEqual(deleted, [chunk.id])
            self.assertEqual(wiki.chunks(123), [])


if __name__ == "__main__":
    unittest.main()
