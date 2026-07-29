from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from hixbot.config import Settings


class SettingsTests(unittest.TestCase):
    def test_bot_owner_ids_are_parsed(self) -> None:
        env = {
            "DISCORD_TOKEN": "token",
            "BOT_OWNER_IDS": "10, 20",
        }
        with patch.dict(os.environ, env, clear=True):
            settings = Settings.from_env()
        self.assertEqual(settings.bot_owner_ids, (10, 20))
        self.assertTrue(settings.is_bot_owner(10))
        self.assertFalse(settings.is_bot_owner(30))
        self.assertEqual(settings.response_context_window_seconds, 180)
        self.assertEqual(settings.response_context_min_messages, 3)
        self.assertEqual(settings.response_context_min_authors, 2)
        self.assertEqual(settings.response_judge_max_context_messages, 8)
        self.assertEqual(settings.response_judge_cooldown_seconds, 30)
        self.assertEqual(settings.retrieval_score_threshold, 0.0)
        self.assertEqual(settings.retrieval_query_context_messages, 3)
        self.assertEqual(settings.retrieval_result_limit, 5)
        self.assertEqual(settings.summary_batch_limit, 80)
        self.assertEqual(settings.llm_timeout_seconds, 60)
        self.assertEqual(settings.llm_health_timeout_seconds, 10)
        self.assertEqual(settings.qdrant_timeout_seconds, 10)
        self.assertTrue(settings.tone_learning_enabled)
        self.assertEqual(settings.reply_temperature, 0.8)
        self.assertEqual(settings.reply_max_tokens, 512)
        self.assertEqual(settings.summary_temperature, 0.3)
        self.assertEqual(settings.summary_max_tokens, 700)
        self.assertEqual(settings.persona_update_temperature, 0.35)
        self.assertEqual(settings.persona_update_max_tokens, 700)
        self.assertEqual(settings.tone_update_temperature, 0.4)
        self.assertEqual(settings.tone_update_max_tokens, 400)
        self.assertEqual(settings.history_learn_temperature, 0.25)
        self.assertEqual(settings.history_learn_max_tokens, 700)
        self.assertEqual(settings.bot_message_log_ttl_seconds, 604800)

    def test_bot_message_log_ttl_seconds_is_parsed_from_env(self) -> None:
        env = {"DISCORD_TOKEN": "token", "BOT_MESSAGE_LOG_TTL_SECONDS": "3600"}
        with patch.dict(os.environ, env, clear=True):
            settings = Settings.from_env()
        self.assertEqual(settings.bot_message_log_ttl_seconds, 3600)

    def test_tone_learning_enabled_parses_falsey_values(self) -> None:
        env = {"DISCORD_TOKEN": "token", "TONE_LEARNING_ENABLED": "false"}
        with patch.dict(os.environ, env, clear=True):
            settings = Settings.from_env()
        self.assertFalse(settings.tone_learning_enabled)

    def test_temperature_and_max_tokens_settings_are_parsed_from_env(self) -> None:
        env = {
            "DISCORD_TOKEN": "token",
            "REPLY_TEMPERATURE": "0.5",
            "REPLY_MAX_TOKENS": "100",
            "SUMMARY_TEMPERATURE": "0.6",
            "SUMMARY_MAX_TOKENS": "200",
            "PERSONA_UPDATE_TEMPERATURE": "0.7",
            "PERSONA_UPDATE_MAX_TOKENS": "300",
            "TONE_UPDATE_TEMPERATURE": "0.8",
            "TONE_UPDATE_MAX_TOKENS": "400",
            "HISTORY_LEARN_TEMPERATURE": "0.9",
            "HISTORY_LEARN_MAX_TOKENS": "500",
        }
        with patch.dict(os.environ, env, clear=True):
            settings = Settings.from_env()
        self.assertEqual(settings.reply_temperature, 0.5)
        self.assertEqual(settings.reply_max_tokens, 100)
        self.assertEqual(settings.summary_temperature, 0.6)
        self.assertEqual(settings.summary_max_tokens, 200)
        self.assertEqual(settings.persona_update_temperature, 0.7)
        self.assertEqual(settings.persona_update_max_tokens, 300)
        self.assertEqual(settings.tone_update_temperature, 0.8)
        self.assertEqual(settings.tone_update_max_tokens, 400)
        self.assertEqual(settings.history_learn_temperature, 0.9)
        self.assertEqual(settings.history_learn_max_tokens, 500)

    def test_new_phase1_settings_are_parsed_from_env(self) -> None:
        env = {
            "DISCORD_TOKEN": "token",
            "RESPONSE_JUDGE_COOLDOWN_SECONDS": "15",
            "RETRIEVAL_SCORE_THRESHOLD": "0.35",
            "RETRIEVAL_QUERY_CONTEXT_MESSAGES": "5",
            "LLM_TIMEOUT_SECONDS": "120",
            "LLM_HEALTH_TIMEOUT_SECONDS": "3",
            "QDRANT_TIMEOUT_SECONDS": "20",
        }
        with patch.dict(os.environ, env, clear=True):
            settings = Settings.from_env()
        self.assertEqual(settings.response_judge_cooldown_seconds, 15)
        self.assertEqual(settings.retrieval_score_threshold, 0.35)
        self.assertEqual(settings.retrieval_query_context_messages, 5)
        self.assertEqual(settings.llm_timeout_seconds, 120)
        self.assertEqual(settings.llm_health_timeout_seconds, 3)
        self.assertEqual(settings.qdrant_timeout_seconds, 20)

    def test_invalid_float_setting_raises(self) -> None:
        env = {
            "DISCORD_TOKEN": "token",
            "RETRIEVAL_SCORE_THRESHOLD": "not-a-number",
        }
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(ValueError):
                Settings.from_env()


if __name__ == "__main__":
    unittest.main()
