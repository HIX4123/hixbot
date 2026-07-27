from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

DECISION_LOGGER_NAME = "hixbot.decisions"


def configure_decision_logger(log_path: Path) -> logging.Logger:
    """A dedicated logger for gate/judge/retrieval decisions, one JSON
    object per line, written to its own file so it stays grep-able
    independent of the regular application log stream. This is the data
    Phase 2 tuning reads from, so it needs to exist before any of that
    tuning can be trusted."""
    logger = logging.getLogger(DECISION_LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(log_path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    return logger


def log_event(logger: logging.Logger, event: str, **fields: Any) -> None:
    logger.info(json.dumps({"event": event, **fields}, ensure_ascii=False, default=str))
