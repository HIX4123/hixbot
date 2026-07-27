from __future__ import annotations

import json
import logging
import tempfile
import unittest
from pathlib import Path

from hixbot.decision_log import DECISION_LOGGER_NAME, configure_decision_logger, log_event


class DecisionLogTests(unittest.TestCase):
    def setUp(self) -> None:
        # The logger is a process-wide singleton keyed by name, so reset its
        # handlers before/after each test to keep tests from leaking into
        # each other's log files.
        self._reset_decision_logger()
        self.addCleanup(self._reset_decision_logger)

    @staticmethod
    def _reset_decision_logger() -> None:
        logger = logging.getLogger(DECISION_LOGGER_NAME)
        for handler in list(logger.handlers):
            handler.close()
            logger.removeHandler(handler)

    def test_log_event_writes_one_json_object_per_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "decisions.log"
            logger = configure_decision_logger(log_path)
            log_event(logger, "gate", guild_id=1, channel_id=2, reason="cooldown")
            log_event(logger, "judge", guild_id=1, channel_id=2, verdict="RESPOND")
            for handler in logger.handlers:
                handler.flush()
            lines = log_path.read_text(encoding="utf-8").splitlines()

        self.assertEqual(len(lines), 2)
        first = json.loads(lines[0])
        self.assertEqual(first["event"], "gate")
        self.assertEqual(first["reason"], "cooldown")
        second = json.loads(lines[1])
        self.assertEqual(second["event"], "judge")
        self.assertEqual(second["verdict"], "RESPOND")

    def test_creates_parent_directory_if_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "nested" / "decisions.log"
            configure_decision_logger(log_path)
            self.assertTrue(log_path.parent.is_dir())

    def test_reconfiguring_does_not_attach_a_second_handler(self) -> None:
        # configure_decision_logger is only meant to be called once per
        # process (from HixbotClient.__init__); this pins down that calling
        # it again is a safe no-op rather than a silently growing handler
        # list that would duplicate every log line.
        with tempfile.TemporaryDirectory() as tmp:
            first_logger = configure_decision_logger(Path(tmp) / "a.log")
            second_logger = configure_decision_logger(Path(tmp) / "b.log")
        self.assertIs(first_logger, second_logger)
        self.assertEqual(len(first_logger.handlers), 1)


if __name__ == "__main__":
    unittest.main()
