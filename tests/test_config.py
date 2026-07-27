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
        self.assertEqual(settings.llm_timeout_seconds, 60)
        self.assertEqual(settings.llm_health_timeout_seconds, 10)
        self.assertEqual(settings.qdrant_timeout_seconds, 10)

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
