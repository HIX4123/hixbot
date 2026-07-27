from __future__ import annotations

import json
import logging
import logging.handlers
from pathlib import Path
from typing import Any

DECISION_LOGGER_NAME = "hixbot.decisions"

# Every gate-evaluated message writes at least one line here, so on an
# active server this can grow quickly; rotate rather than growing forever.
_MAX_BYTES = 10 * 1024 * 1024
_BACKUP_COUNT = 5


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
        handler = logging.handlers.RotatingFileHandler(
            log_path, maxBytes=_MAX_BYTES, backupCount=_BACKUP_COUNT, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    return logger


def log_event(logger: logging.Logger, event: str, **fields: Any) -> None:
    logger.info(json.dumps({"event": event, **fields}, ensure_ascii=False, default=str))
