from __future__ import annotations

import json
import unittest

from hixbot.models import BufferedMessage, ChatResult
from hixbot.response_judge import ResponseJudge


class CapturingLogger:
    def __init__(self) -> None:
        self.records: list[str] = []

    def info(self, msg: str, *args: object, **kwargs: object) -> None:
        self.records.append(msg)


class FakeChat:
    def __init__(self, content: str | None = None, *, fail: bool = False) -> None:
        self.content = content or "STAY_QUIET"
        self.fail = fail
        self.calls = 0
        self.last_temperature: float | None = None
        self.last_max_tokens: int | None = None

    async def complete(self, messages, *, temperature=0.8, max_tokens=512):
        self.calls += 1
        self.last_temperature = temperature
        self.last_max_tokens = max_tokens
        if self.fail:
            raise RuntimeError("judge failed")
        return ChatResult(provider="fake", content=self.content)


def make_context() -> list[BufferedMessage]:
    return [
        BufferedMessage(
            id=1,
            guild_id=1,
            channel_id=2,
            author_id=10,
            author_name="a",
            content="오늘 뭐 하지?",
            created_at=100,
        ),
        BufferedMessage(
            id=2,
            guild_id=1,
            channel_id=2,
            author_id=11,
            author_name="b",
            content="가볍게 한 판?",
            created_at=101,
        ),
    ]


class ResponseJudgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_respond_verdict_returns_true(self) -> None:
        chat = FakeChat("RESPOND")
        judge = ResponseJudge(chat=chat)
        result = await judge.should_respond(
            recent_messages=make_context(),
            persona_profile="- 짧게 드립친다.",
            current_author="a",
            current_message="그럼 뭐 할까",
        )
        self.assertTrue(result)
        self.assertEqual(chat.last_temperature, 0.0)
        self.assertEqual(chat.last_max_tokens, 8)

    async def test_stay_quiet_and_malformed_verdict_return_false(self) -> None:
        quiet = ResponseJudge(chat=FakeChat("STAY_QUIET"))
        malformed = ResponseJudge(chat=FakeChat("아마 답해도 됨"))
        self.assertFalse(
            await quiet.should_respond(
                recent_messages=make_context(),
                persona_profile=None,
                current_author="a",
                current_message="음",
            )
        )
        self.assertFalse(
            await malformed.should_respond(
                recent_messages=make_context(),
                persona_profile=None,
                current_author="a",
                current_message="음",
            )
        )

    async def test_provider_failure_returns_false(self) -> None:
        judge = ResponseJudge(chat=FakeChat(fail=True))
        with self.assertLogs("hixbot.response_judge", level="WARNING"):
            result = await judge.should_respond(
                recent_messages=make_context(),
                persona_profile=None,
                current_author="a",
                current_message="음",
            )
        self.assertFalse(result)

    async def test_logs_verdict_latency_and_provider(self) -> None:
        logger = CapturingLogger()
        judge = ResponseJudge(chat=FakeChat("RESPOND"), decision_logger=logger)
        await judge.should_respond(
            recent_messages=make_context(),
            persona_profile=None,
            current_author="a",
            current_message="같이 할까?",
            guild_id=1,
            channel_id=2,
        )
        self.assertEqual(len(logger.records), 1)
        payload = json.loads(logger.records[0])
        self.assertEqual(payload["event"], "judge")
        self.assertEqual(payload["guild_id"], 1)
        self.assertEqual(payload["channel_id"], 2)
        self.assertEqual(payload["verdict"], "RESPOND")
        self.assertEqual(payload["provider"], "fake")
        self.assertIsInstance(payload["latency_ms"], int)

    async def test_logs_error_verdict_distinctly_from_a_genuine_stay_quiet(self) -> None:
        # response_judge fails closed, so without this the log can't tell
        # "the judge said no" apart from "the judge call itself broke" —
        # exactly the ambiguity ROADMAP.md Phase 2.1 needs resolved before
        # the gate can be tuned from real data.
        logger = CapturingLogger()
        judge = ResponseJudge(chat=FakeChat(fail=True), decision_logger=logger)
        with self.assertLogs("hixbot.response_judge", level="WARNING"):
            result = await judge.should_respond(
                recent_messages=make_context(),
                persona_profile=None,
                current_author="a",
                current_message="음",
            )
        self.assertFalse(result)
        payload = json.loads(logger.records[0])
        self.assertEqual(payload["verdict"], "ERROR")
        self.assertIsNone(payload["provider"])

    async def test_missing_decision_logger_is_a_no_op(self) -> None:
        judge = ResponseJudge(chat=FakeChat("RESPOND"))
        result = await judge.should_respond(
            recent_messages=make_context(),
            persona_profile=None,
            current_author="a",
            current_message="같이 할까?",
        )
        self.assertTrue(result)


if __name__ == "__main__":
    unittest.main()
