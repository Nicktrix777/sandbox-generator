"""
metrics/collector.py — Structured metrics collection.

ExecutionMetrics  — captured after every sandbox code execution
SessionMetrics    — captured when a session stops or expires

Records are written as JSONL to the audit directory.
Future: also emit as Redis stream events to the control plane.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path

from infrastructure.logging import get_logger


@dataclass
class ExecutionMetrics:
    session_id: str
    language: str
    exit_code: int
    duration_ms: float
    stdout_bytes: int
    stderr_bytes: int
    timestamp: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()

    @property
    def succeeded(self) -> bool:
        return self.exit_code == 0


@dataclass
class SessionMetrics:
    session_id: str
    user_id: str
    active_minutes: float
    final_state: str
    image: str
    timestamp: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()


class MetricsCollector:
    """
    Writes structured metrics records to an append-only JSONL file.

    Each line is one JSON record — easy to ingest into any analytics
    system later (BigQuery, ClickHouse, Postgres COPY, etc.).

    Future: also emit as Redis stream events to the control plane.
    """

    def __init__(self, audit_path: Path):
        self.metrics_path = audit_path / "metrics.jsonl"
        self.metrics_path.parent.mkdir(parents=True, exist_ok=True)
        self.logger = get_logger(self.__class__.__name__)

    def record_execution(self, metrics: ExecutionMetrics) -> None:
        self._append({
            "type": "sandbox.code_executed",
            **asdict(metrics),
        })
        self.logger.info(
            "sandbox.code_executed",
            extra={
                "event": "sandbox.code_executed",
                "session_id": metrics.session_id,
                "language": metrics.language,
                "exit_code": metrics.exit_code,
                "duration_ms": metrics.duration_ms,
                "succeeded": metrics.succeeded,
            },
        )

    def record_session(self, metrics: SessionMetrics) -> None:
        self._append({
            "type": "sandbox.session_stopped",
            **asdict(metrics),
        })
        from infrastructure.logging import mask_user_id  # avoid circular at module level
        self.logger.info(
            "sandbox.session_stopped",
            extra={
                "event": "sandbox.session_stopped",
                "session_id": metrics.session_id,
                "user_id": mask_user_id(metrics.user_id),
                "active_minutes": metrics.active_minutes,
                "final_state": metrics.final_state,
            },
        )

    def _append(self, record: dict) -> None:
        with open(self.metrics_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
