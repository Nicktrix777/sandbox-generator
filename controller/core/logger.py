from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


AUDIT_PATH = Path(os.getenv("AUDIT_PATH", "/audit")).resolve()
AUDIT_FILE = AUDIT_PATH / "change_log.jsonl"


class JSONAuditHandler(logging.Handler):
    """
    Custom logging handler that writes structured JSON lines
    to an append-only audit log file.

    Each log entry is one JSON object per line.
    """

    def emit(self, record: logging.LogRecord) -> None:
        try:
            log_entry = self._build_log_entry(record)
            self._write_entry(log_entry)
        except Exception:
            # Logging must never crash the controller.
            # Fail silently in extreme cases.
            pass

    def _build_log_entry(self, record: logging.LogRecord) -> Dict[str, Any]:
        timestamp = datetime.now(timezone.utc).isoformat()

        metadata = {}

        # Capture structured extras (excluding built-in attributes)
        for key, value in record.__dict__.items():
            if key not in logging.LogRecord("", "", "", "", "", (), None).__dict__:
                metadata[key] = value

        # Ensure deterministic schema
        return {
            "timestamp": timestamp,
            "level": record.levelname,
            "component": record.name,
            "event": metadata.pop("event", record.getMessage()),
            "metadata": metadata,
        }

    def _write_entry(self, entry: Dict[str, Any]) -> None:
        AUDIT_PATH.mkdir(parents=True, exist_ok=True)

        # Open in append mode, write one line, close immediately
        # This ensures best-effort atomic writes.
        with open(AUDIT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False))
            f.write("\n")


def get_logger(name: str) -> logging.Logger:
    """
    Returns a structured JSON logger bound to a component name.
    """

    logger = logging.getLogger(name)

    # Avoid duplicate handlers
    if not any(isinstance(h, JSONAuditHandler) for h in logger.handlers):
        logger.setLevel(logging.INFO)
        logger.addHandler(JSONAuditHandler())
        logger.propagate = False  # Prevent root logger duplication

    return logger