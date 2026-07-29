from __future__ import annotations

import json
import unittest

from hixbot.dashboard import _percentile, aggregate_decision_log_lines


class PercentileTests(unittest.TestCase):
    def test_empty_returns_none(self) -> None:
        self.assertIsNone(_percentile([], 0.5))

    def test_p50_and_p95_on_sorted_values(self) -> None:
        values = list(range(1, 101))  # 1..100, already sorted
        self.assertEqual(_percentile(values, 0.50), 51)
        self.assertEqual(_percentile(values, 0.95), 96)


class AggregateDecisionLogLinesTests(unittest.TestCase):
    def test_counts_gate_reasons_and_judge_verdicts(self) -> None:
        lines = [
            json.dumps({"event": "gate", "reason": "cooldown"}),
            json.dumps({"event": "gate", "reason": "cooldown"}),
            json.dumps({"event": "gate", "reason": "mentioned"}),
            json.dumps({"event": "judge", "verdict": "RESPOND", "latency_ms": 100}),
            json.dumps({"event": "judge", "verdict": "STAY_QUIET", "latency_ms": 300}),
            json.dumps({"event": "reply", "sent": True}),
            json.dumps({"event": "reply", "sent": False}),
        ]
        result = aggregate_decision_log_lines(lines)
        self.assertEqual(result["gate_reasons"], {"cooldown": 2, "mentioned": 1})
        self.assertEqual(result["judge_verdicts"], {"RESPOND": 1, "STAY_QUIET": 1})
        self.assertEqual(result["judge_latency_p50_ms"], 300)
        self.assertEqual(result["reply_sent"], 1)
        self.assertEqual(result["reply_total"], 2)
        self.assertEqual(result["lines_scanned"], len(lines))

    def test_malformed_lines_are_skipped(self) -> None:
        lines = ["not json", json.dumps({"event": "gate", "reason": "cooldown"})]
        result = aggregate_decision_log_lines(lines)
        self.assertEqual(result["gate_reasons"], {"cooldown": 1})

    def test_empty_input(self) -> None:
        result = aggregate_decision_log_lines([])
        self.assertEqual(result["lines_scanned"], 0)
        self.assertEqual(result["gate_reasons"], {})
        self.assertIsNone(result["judge_latency_p50_ms"])


if __name__ == "__main__":
    unittest.main()
