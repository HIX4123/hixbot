from __future__ import annotations

import logging
import time

from .decision_log import log_event
from .models import BufferedMessage
from .prompts import build_response_judge_messages
from .providers import ChatProvider


LOGGER = logging.getLogger(__name__)


class ResponseJudge:
    def __init__(self, *, chat: ChatProvider, decision_logger: logging.Logger | None = None) -> None:
        self.chat = chat
        self.decision_logger = decision_logger

    async def should_respond(
        self,
        *,
        recent_messages: list[BufferedMessage],
        persona_profile: str | None,
        current_author: str,
        current_message: str,
        guild_id: int | None = None,
        channel_id: int | None = None,
    ) -> bool:
        started = time.monotonic()
        try:
            result = await self.chat.complete(
                build_response_judge_messages(
                    recent_messages=recent_messages,
                    persona_profile=persona_profile,
                    current_author=current_author,
                    current_message=current_message,
                ),
                temperature=0.0,
                max_tokens=8,
            )
        except Exception as exc:
            LOGGER.warning("Response judge failed: %s", exc)
            # Distinct from a genuine STAY_QUIET verdict: this is the judge
            # call itself failing (fail-closed), which a STAY_QUIET-heavy
            # log would otherwise mask as "the bot decided to be quiet."
            self._log_verdict(guild_id, channel_id, verdict="ERROR", started=started, provider=None)
            return False
        verdict = result.content.strip().upper()
        self._log_verdict(guild_id, channel_id, verdict=verdict, started=started, provider=result.provider)
        return verdict == "RESPOND"

    def _log_verdict(
        self,
        guild_id: int | None,
        channel_id: int | None,
        *,
        verdict: str,
        started: float,
        provider: str | None,
    ) -> None:
        if self.decision_logger is None:
            return
        latency_ms = int((time.monotonic() - started) * 1000)
        log_event(
            self.decision_logger,
            "judge",
            guild_id=guild_id,
            channel_id=channel_id,
            verdict=verdict,
            latency_ms=latency_ms,
            provider=provider,
        )
