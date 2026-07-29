from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _parse_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if not value:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def _parse_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if not value:
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc


def _parse_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if not value:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_guild_ids(value: str | None) -> tuple[int, ...]:
    if not value:
        return ()
    guild_ids: list[int] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        guild_ids.append(int(part))
    return tuple(guild_ids)


@dataclass(frozen=True)
class Settings:
    discord_token: str
    discord_guild_ids: tuple[int, ...]
    bot_owner_ids: tuple[int, ...]
    data_dir: Path
    primary_provider: str
    fallback_provider: str | None
    ollama_base_url: str
    ollama_chat_model: str
    ollama_embed_model: str
    gemini_api_key: str | None
    gemini_model: str
    qdrant_url: str
    qdrant_collection_prefix: str
    message_ttl_seconds: int
    summary_interval_seconds: int
    min_summary_messages: int
    max_context_messages: int
    default_reply_cooldown_seconds: int
    max_response_chars: int
    response_context_window_seconds: int
    response_context_min_messages: int
    response_context_min_authors: int
    response_judge_max_context_messages: int
    response_judge_cooldown_seconds: int
    retrieval_score_threshold: float
    retrieval_query_context_messages: int
    retrieval_result_limit: int
    summary_batch_limit: int
    llm_timeout_seconds: int
    llm_health_timeout_seconds: int
    qdrant_timeout_seconds: int
    decision_log_path: Path
    tone_learning_enabled: bool
    reply_temperature: float
    reply_max_tokens: int
    summary_temperature: float
    summary_max_tokens: int
    persona_update_temperature: float
    persona_update_max_tokens: int
    tone_update_temperature: float
    tone_update_max_tokens: int
    history_learn_temperature: float
    history_learn_max_tokens: int
    learn_batch_messages: int
    learn_sleep_seconds: int
    learn_history_ttl_seconds: int
    bot_message_log_ttl_seconds: int
    dashboard_enabled: bool
    dashboard_host: str
    dashboard_port: int

    @classmethod
    def from_env(cls) -> "Settings":
        token = os.getenv("DISCORD_TOKEN", "").strip()
        fallback = os.getenv("FALLBACK_PROVIDER", "gemini").strip().lower() or None
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip() or None
        data_dir = Path(os.getenv("DATA_DIR", "./data")).expanduser()
        decision_log_path = (
            Path(os.getenv("DECISION_LOG_PATH")).expanduser()
            if os.getenv("DECISION_LOG_PATH")
            else data_dir / "decisions.log"
        )
        return cls(
            discord_token=token,
            discord_guild_ids=_parse_guild_ids(os.getenv("DISCORD_GUILD_IDS")),
            bot_owner_ids=_parse_guild_ids(os.getenv("BOT_OWNER_IDS")),
            data_dir=data_dir,
            primary_provider=os.getenv("PRIMARY_PROVIDER", "ollama").strip().lower(),
            fallback_provider=fallback,
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
            ollama_chat_model=os.getenv("OLLAMA_CHAT_MODEL", "qwen2.5:7b-instruct"),
            ollama_embed_model=os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text"),
            gemini_api_key=gemini_key,
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash"),
            qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333").rstrip("/"),
            qdrant_collection_prefix=os.getenv("QDRANT_COLLECTION_PREFIX", "hixbot_wiki"),
            message_ttl_seconds=_parse_int("MESSAGE_TTL_SECONDS", 21600),
            summary_interval_seconds=_parse_int("SUMMARY_INTERVAL_SECONDS", 900),
            min_summary_messages=_parse_int("MIN_SUMMARY_MESSAGES", 20),
            max_context_messages=_parse_int("MAX_CONTEXT_MESSAGES", 20),
            default_reply_cooldown_seconds=_parse_int("DEFAULT_REPLY_COOLDOWN_SECONDS", 45),
            max_response_chars=_parse_int("MAX_RESPONSE_CHARS", 1800),
            response_context_window_seconds=_parse_int("RESPONSE_CONTEXT_WINDOW_SECONDS", 180),
            response_context_min_messages=_parse_int("RESPONSE_CONTEXT_MIN_MESSAGES", 3),
            response_context_min_authors=_parse_int("RESPONSE_CONTEXT_MIN_AUTHORS", 2),
            response_judge_max_context_messages=_parse_int("RESPONSE_JUDGE_MAX_CONTEXT_MESSAGES", 8),
            response_judge_cooldown_seconds=_parse_int("RESPONSE_JUDGE_COOLDOWN_SECONDS", 30),
            retrieval_score_threshold=_parse_float("RETRIEVAL_SCORE_THRESHOLD", 0.0),
            retrieval_query_context_messages=_parse_int("RETRIEVAL_QUERY_CONTEXT_MESSAGES", 3),
            retrieval_result_limit=_parse_int("RETRIEVAL_RESULT_LIMIT", 5),
            summary_batch_limit=_parse_int("SUMMARY_BATCH_LIMIT", 80),
            llm_timeout_seconds=_parse_int("LLM_TIMEOUT_SECONDS", 60),
            llm_health_timeout_seconds=_parse_int("LLM_HEALTH_TIMEOUT_SECONDS", 10),
            qdrant_timeout_seconds=_parse_int("QDRANT_TIMEOUT_SECONDS", 10),
            decision_log_path=decision_log_path,
            tone_learning_enabled=_parse_bool("TONE_LEARNING_ENABLED", True),
            reply_temperature=_parse_float("REPLY_TEMPERATURE", 0.8),
            reply_max_tokens=_parse_int("REPLY_MAX_TOKENS", 512),
            summary_temperature=_parse_float("SUMMARY_TEMPERATURE", 0.3),
            summary_max_tokens=_parse_int("SUMMARY_MAX_TOKENS", 700),
            persona_update_temperature=_parse_float("PERSONA_UPDATE_TEMPERATURE", 0.35),
            persona_update_max_tokens=_parse_int("PERSONA_UPDATE_MAX_TOKENS", 700),
            tone_update_temperature=_parse_float("TONE_UPDATE_TEMPERATURE", 0.4),
            tone_update_max_tokens=_parse_int("TONE_UPDATE_MAX_TOKENS", 400),
            history_learn_temperature=_parse_float("HISTORY_LEARN_TEMPERATURE", 0.25),
            history_learn_max_tokens=_parse_int("HISTORY_LEARN_MAX_TOKENS", 700),
            learn_batch_messages=_parse_int("LEARN_BATCH_MESSAGES", 50),
            learn_sleep_seconds=_parse_int("LEARN_SLEEP_SECONDS", 60),
            learn_history_ttl_seconds=_parse_int("LEARN_HISTORY_TTL_SECONDS", 21600),
            bot_message_log_ttl_seconds=_parse_int("BOT_MESSAGE_LOG_TTL_SECONDS", 604800),
            # Off by default: several of dashboard.py's panels (channel
            # policies, mutes, audit log, learn jobs, wiki) call SQLiteStore
            # methods that don't exist yet (see ROADMAP.md 2.5) and will
            # 500. Flip this on once those gaps are closed.
            dashboard_enabled=_parse_bool("DASHBOARD_ENABLED", False),
            # Loopback by default: the dashboard has no auth and exposes
            # destructive endpoints (persona/tone reset, wiki delete, mute
            # add), so it should not be reachable off-box without a
            # deliberate opt-in.
            dashboard_host=os.getenv("DASHBOARD_HOST", "127.0.0.1").strip() or "127.0.0.1",
            dashboard_port=_parse_int("DASHBOARD_PORT", 8787),
        )

    def require_token(self) -> None:
        if not self.discord_token:
            raise RuntimeError("DISCORD_TOKEN is required")

    def is_bot_owner(self, user_id: int) -> bool:
        return user_id in self.bot_owner_ids
