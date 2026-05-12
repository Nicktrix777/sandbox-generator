"""
metrics/tests/test_collector.py — Unit tests for MetricsCollector.
Migrated from tests/test_metrics.py (collector section).
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import json
import pytest
from metrics.collector import MetricsCollector, ExecutionMetrics, SessionMetrics


@pytest.fixture
def collector(tmp_path):
    return MetricsCollector(tmp_path)


def test_records_execution_to_jsonl(collector, tmp_path):
    collector.record_execution(ExecutionMetrics(
        session_id="s1", language="python", exit_code=0,
        duration_ms=42.5, stdout_bytes=100, stderr_bytes=0,
    ))
    lines = (tmp_path / "metrics.jsonl").read_text().strip().splitlines()
    record = json.loads(lines[0])
    assert record["type"] == "sandbox.code_executed"
    assert record["duration_ms"] == 42.5


def test_records_session_to_jsonl(collector, tmp_path):
    collector.record_session(SessionMetrics(
        session_id="s2", user_id="u2",
        active_minutes=15.3, final_state="STOPPED", image="python:3.11-slim",
    ))
    lines = (tmp_path / "metrics.jsonl").read_text().strip().splitlines()
    record = json.loads(lines[0])
    assert record["type"] == "sandbox.session_stopped"
    assert record["active_minutes"] == 15.3


def test_multiple_records_appended(collector, tmp_path):
    for i in range(5):
        collector.record_execution(ExecutionMetrics(
            session_id=f"s{i}", language="bash", exit_code=0,
            duration_ms=float(i * 10), stdout_bytes=0, stderr_bytes=0,
        ))
    lines = (tmp_path / "metrics.jsonl").read_text().strip().splitlines()
    assert len(lines) == 5


def test_succeeded_property():
    assert ExecutionMetrics("s", "python", 0, 10.0, 100, 0).succeeded is True
    assert ExecutionMetrics("s", "python", 1, 10.0, 0, 50).succeeded is False
