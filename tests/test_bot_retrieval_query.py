from __future__ import annotations

import unittest
from types import SimpleNamespace

from hixbot.bot import HixbotClient
from hixbot.models import BufferedMessage


def _message(content: str, *, id: int = 1) -> BufferedMessage:
    return BufferedMessage(
        id=id,
        guild_id=1,
        channel_id=2,
        author_id=3,
        author_name="a",
        content=content,
        created_at=100,
    )


class RetrievalQueryTextTests(unittest.TestCase):
    def make_client(self, *, context_messages: int) -> HixbotClient:
        client = object.__new__(HixbotClient)
        client.settings = SimpleNamespace(retrieval_query_context_messages=context_messages)
        return client

    def test_folds_in_recent_context_for_a_short_reactive_message(self) -> None:
        client = self.make_client(context_messages=3)
        recent = [_message("발로란트 한 판 하실 분", id=10), _message("ㄱㄱ 콜", id=11)]
        text = client._retrieval_query_text(recent, "ㅋㅋ")
        self.assertEqual(text, "발로란트 한 판 하실 분\nㄱㄱ 콜\nㅋㅋ")

    def test_only_uses_the_configured_window_size(self) -> None:
        client = self.make_client(context_messages=1)
        recent = [_message("첫 메시지", id=10), _message("두번째 메시지", id=11)]
        text = client._retrieval_query_text(recent, "지금 메시지")
        self.assertEqual(text, "두번째 메시지\n지금 메시지")

    def test_skips_context_entirely_when_window_is_zero(self) -> None:
        client = self.make_client(context_messages=0)
        recent = [_message("무시될 맥락", id=10)]
        text = client._retrieval_query_text(recent, "지금 메시지")
        self.assertEqual(text, "지금 메시지")

    def test_ignores_blank_context_messages(self) -> None:
        client = self.make_client(context_messages=3)
        recent = [_message("   ", id=10), _message("실제 내용", id=11)]
        text = client._retrieval_query_text(recent, "현재")
        self.assertEqual(text, "실제 내용\n현재")

    def test_does_not_duplicate_the_current_message(self) -> None:
        # on_message appends the current message to the buffer before
        # _build_reply runs, so `recent` (fetched afterwards) normally
        # already ends with the current message. Without deduping, it would
        # show up twice in the embedded query text.
        client = self.make_client(context_messages=3)
        recent = [
            _message("발로란트 한 판 하실 분", id=10),
            _message("아무말", id=11),
            _message("ㅋㅋ", id=12),
        ]
        text = client._retrieval_query_text(recent, "ㅋㅋ", current_buffer_id=12)
        self.assertEqual(text, "발로란트 한 판 하실 분\n아무말\nㅋㅋ")

    def test_keeps_a_full_window_of_context_even_after_dropping_the_duplicate(self) -> None:
        # Regression test: recent[-window:] alone would include the (soon
        # to be dropped) duplicate current-message entry, leaving only
        # window-1 real context messages after the drop. Fetching one extra
        # candidate up front keeps the window full.
        client = self.make_client(context_messages=2)
        recent = [
            _message("첫번째", id=10),
            _message("두번째", id=11),
            _message("세번째", id=12),
            _message("ㅋㅋ", id=13),
        ]
        text = client._retrieval_query_text(recent, "ㅋㅋ", current_buffer_id=13)
        self.assertEqual(text, "두번째\n세번째\nㅋㅋ")

    def test_does_not_drop_a_genuine_earlier_message_with_the_same_text(self) -> None:
        # Dedup is id-based, not content-based: an earlier message that
        # merely has the same text as the current one is real context and
        # must survive.
        client = self.make_client(context_messages=3)
        recent = [_message("ㅋㅋ", id=10), _message("ㅋㅋ", id=11)]
        text = client._retrieval_query_text(recent, "ㅋㅋ", current_buffer_id=11)
        self.assertEqual(text, "ㅋㅋ\nㅋㅋ")

    def test_appends_current_message_when_it_was_not_buffered(self) -> None:
        # e.g. a mention/reply on a channel with remember disabled: the
        # current message never made it into the buffer, so `recent` won't
        # contain it and it must still be appended.
        client = self.make_client(context_messages=3)
        recent = [_message("이전 대화", id=5)]
        text = client._retrieval_query_text(recent, "@hixbot 뭐해")
        self.assertEqual(text, "이전 대화\n@hixbot 뭐해")


class FilterRetrievedChunksTests(unittest.TestCase):
    def make_client(self, *, threshold: float) -> HixbotClient:
        client = object.__new__(HixbotClient)
        client.settings = SimpleNamespace(retrieval_score_threshold=threshold)
        return client

    def test_drops_chunks_below_the_threshold(self) -> None:
        from hixbot.models import RetrievedChunk, WikiChunk

        def chunk(score: float) -> RetrievedChunk:
            return RetrievedChunk(
                chunk=WikiChunk(id="x", guild_id=1, heading="h", text="t", path="p"),
                score=score,
            )

        client = self.make_client(threshold=0.5)
        retrieved = [chunk(0.9), chunk(0.4), chunk(0.5)]
        filtered = client._filter_retrieved_chunks(retrieved)
        self.assertEqual([item.score for item in filtered], [0.9, 0.5])

    def test_zero_threshold_is_the_conservative_default(self) -> None:
        from hixbot.models import RetrievedChunk, WikiChunk

        def chunk(score: float) -> RetrievedChunk:
            return RetrievedChunk(
                chunk=WikiChunk(id="x", guild_id=1, heading="h", text="t", path="p"),
                score=score,
            )

        client = self.make_client(threshold=0.0)
        # The default of 0.0 exists because there is no real embedding-score
        # data yet to justify a real floor (see ROADMAP.md Phase 2.2), not
        # because 0.0 is a good value — it should behave close to a no-op,
        # only dropping genuinely opposite (negative-cosine) matches.
        retrieved = [chunk(0.9), chunk(0.0), chunk(-0.1)]
        filtered = client._filter_retrieved_chunks(retrieved)
        self.assertEqual([item.score for item in filtered], [0.9, 0.0])


if __name__ == "__main__":
    unittest.main()
