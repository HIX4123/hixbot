from __future__ import annotations

from .models import BufferedMessage
from .prompts import NO_PERSONA_UPDATE_TOKEN, build_persona_update_messages, matches_sentinel
from .providers import ChatProvider
from .storage import SQLiteStore


class PersonaProfileUpdater:
    def __init__(
        self,
        *,
        store: SQLiteStore,
        chat: ChatProvider,
        temperature: float = 0.35,
        max_tokens: int = 700,
    ) -> None:
        self.store = store
        self.chat = chat
        self.temperature = temperature
        self.max_tokens = max_tokens

    async def update_from_messages(self, messages: list[BufferedMessage]) -> bool:
        if not messages:
            return False
        current = self.store.get_persona_profile()
        result = await self.chat.complete(
            build_persona_update_messages(
                existing_profile=current.profile_markdown if current else None,
                messages=messages,
            ),
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        profile = result.content.strip()
        if matches_sentinel(profile, NO_PERSONA_UPDATE_TOKEN):
            return False
        self.store.save_persona_profile(
            profile,
            message_count_delta=len(messages),
        )
        return True
