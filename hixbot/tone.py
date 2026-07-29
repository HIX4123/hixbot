from __future__ import annotations

import logging

from .models import BufferedMessage
from .prompts import NO_TONE_UPDATE_TOKEN, build_tone_update_messages, matches_sentinel
from .providers import ChatProvider
from .storage import SQLiteStore


LOGGER = logging.getLogger(__name__)

_MIN_BULLETS = 5
_MAX_BULLETS = 8
_MAX_BULLET_CHARS = 60


def validate_tone_format(text: str) -> bool:
    """Format constraint from ROADMAP.md Phase 2.3: 5-8 bullet points,
    each 60 characters or under. Deliberately doesn't require exact
    category headers — an LLM's heading wording varies run to run — just
    the bullet shape, which is what actually keeps the block short and
    promptable."""
    bullets = [
        line.strip().lstrip("-•*").strip()
        for line in text.splitlines()
        if line.strip().startswith(("-", "•", "*"))
    ]
    if not (_MIN_BULLETS <= len(bullets) <= _MAX_BULLETS):
        return False
    return all(len(bullet) <= _MAX_BULLET_CHARS for bullet in bullets)


def mentions_specific_person(text: str, author_names: list[str]) -> bool:
    """Heuristic guard for the safety floor's anti-impersonation rule: a
    tone descriptor should describe a style, not point at a specific
    member. If the generated text repeats one of the batch's own author
    display names verbatim, treat that as a sign it drifted into "talk
    like <name>" territory and reject the update rather than try to be
    clever about intent."""
    lowered = text.lower()
    return any(name.strip().lower() in lowered for name in author_names if name.strip())


class ToneProfileUpdater:
    def __init__(
        self,
        *,
        store: SQLiteStore,
        chat: ChatProvider,
        temperature: float = 0.4,
        max_tokens: int = 400,
    ) -> None:
        self.store = store
        self.chat = chat
        self.temperature = temperature
        self.max_tokens = max_tokens

    async def update_from_messages(self, messages: list[BufferedMessage]) -> bool:
        if not messages:
            return False
        current = self.store.get_tone_profile()
        result = await self.chat.complete(
            build_tone_update_messages(
                existing_tone=current.tone_markdown if current else None,
                messages=messages,
            ),
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        tone = result.content.strip()
        if matches_sentinel(tone, NO_TONE_UPDATE_TOKEN):
            return False
        author_names = [message.author_name for message in messages]
        if mentions_specific_person(tone, author_names):
            LOGGER.warning("Tone update rejected: output mentions a specific author name")
            return False
        if not validate_tone_format(tone):
            LOGGER.warning("Tone update rejected: failed bullet format validation")
            return False
        self.store.save_tone_profile(tone, source="learned")
        return True
