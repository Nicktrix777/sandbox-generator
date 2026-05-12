"""
Phase 2 tests — sandbox metrics, error paths, and session active minutes.
No live Docker required.
"""

import os
import sys
import json
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from datetime import datetime, timezone, timedelta


# ---------------------------------------------------------------------------
# Sandbox metrics — execute() return value
# ---------------------------------------------------------------------------

class TestSandboxExecuteMetrics:
    def test_duration_ms_present_and_positive(self, tmp_path):
        from execution.sandbox import Sandbox
        sb = Sandbox(workspace_path=tmp_path)
        result = sb.execute("ws1", "python", 'print("ok")')
        assert "duration_ms" in result
        assert result["duration_ms"] >= 0

    def test_exit_code_zero_on_success(self, tmp_path):
        from execution.sandbox import Sandbox
        sb = Sandbox(workspace_path=tmp_path)
        result = sb.execute("ws1", "python", 'print("ok")')
        assert result["exit_code"] == 0

    def test_exit_code_nonzero_on_failure(self, tmp_path):
        from execution.sandbox import Sandbox
        sb = Sandbox(workspace_path=tmp_path)
        result = sb.execute("ws1", "python", 'import sys; sys.exit(42)')
        assert result["exit_code"] == 42

    def test_stdout_bytes_counted(self, tmp_path):
        from execution.sandbox import Sandbox
        sb = Sandbox(workspace_path=tmp_path)
        result = sb.execute("ws1", "python", 'print("hello")')
        assert result["stdout_bytes"] > 0

    def test_stderr_bytes_counted_on_error(self, tmp_path):
        from execution.sandbox import Sandbox
        sb = Sandbox(workspace_path=tmp_path)
        result = sb.execute("ws1", "python", 'import sys; print("err", file=sys.stderr)')
        assert result["stderr_bytes"] > 0

    def test_language_echoed_in_result(self, tmp_path):
        from execution.sandbox import Sandbox
        sb = Sandbox(workspace_path=tmp_path)
        result = sb.execute("ws1", "bash", 'echo hi')
        assert result["language"] == "bash"

    def test_workspace_id_echoed_in_result(self, tmp_path):
        from execution.sandbox import Sandbox
        sb = Sandbox(workspace_path=tmp_path)
        result = sb.execute("my-session", "python", 'pass')
        assert result["workspace_id"] == "my-session"


class TestSandboxErrorPaths:
    def test_syntax_error_captured_in_output(self, tmp_path):
        from execution.sandbox import Sandbox
        sb = Sandbox(workspace_path=tmp_path)
        result = sb.execute("ws1", "python", 'def broken(: pass')
        # Either output or stderr_bytes shows something went wrong
        assert result["exit_code"] != 0 or len(result["output"]) > 0

    def test_unsupported_language_raises(self, tmp_path):
        from execution.sandbox import Sandbox
        sb = Sandbox(workspace_path=tmp_path)
        with pytest.raises(ValueError, match="Unsupported language"):
            sb.execute("ws1", "ruby", 'puts "hi"')

    def test_bash_nonzero_exit_captured(self, tmp_path):
        from execution.sandbox import Sandbox
        sb = Sandbox(workspace_path=tmp_path)
        result = sb.execute("ws1", "bash", 'exit 1')
        assert result["exit_code"] == 1


# ---------------------------------------------------------------------------
# Session active minutes
# ---------------------------------------------------------------------------

class TestSessionActiveMinutes:
    def test_active_session_duration_grows_over_time(self, tmp_path, mock_redis):
        from sessions.registry import SessionRegistry
        reg = SessionRegistry(mock_redis)
        # Created 5 minutes ago
        created_at = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        reg.create_session(
            session_id="s1",
            container_id="c1",
            user_id="u1",
            expires_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
            image="python:3.11-slim",
        )
        # Manually backdate created_at
        mock_redis.db["session:s1"]["created_at"] = created_at

        minutes = reg.get_active_minutes("s1")
        assert minutes >= 4.9  # at least ~5 minutes

    def test_stopped_session_uses_stopped_at(self, tmp_path, mock_redis):
        from sessions.registry import SessionRegistry
        from sessions.registry import SessionState
        reg = SessionRegistry(mock_redis)

        # Session ran for exactly 10 minutes
        created_at = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
        stopped_at = datetime.now(timezone.utc).isoformat()

        reg.create_session(
            session_id="s2",
            container_id="c2",
            user_id="u2",
            expires_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
            image="python:3.11-slim",
        )
        mock_redis.db["session:s2"]["created_at"] = created_at
        mock_redis.db["session:s2"]["stopped_at"] = stopped_at
        mock_redis.db["session:s2"]["state"] = SessionState.STOPPED.name

        minutes = reg.get_active_minutes("s2")
        assert 9.9 <= minutes <= 10.1

    def test_missing_session_returns_zero(self, tmp_path, mock_redis):
        from sessions.registry import SessionRegistry
        reg = SessionRegistry(mock_redis)
        assert reg.get_active_minutes("nonexistent") == 0.0

    def test_stopped_at_set_on_stop(self, tmp_path, mock_redis):
        """update_state to STOPPED should populate stopped_at automatically."""
        from sessions.registry import SessionRegistry
        from sessions.registry import SessionState
        reg = SessionRegistry(mock_redis)
        reg.create_session(
            session_id="s3", container_id="c3", user_id="u3",
            expires_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
            image="python:3.11-slim",
        )
        reg.update_state("s3", SessionState.STOPPED)
        session = reg.get_session("s3")
        assert "stopped_at" in session
        assert session["stopped_at"] is not None

    def test_stopped_at_set_on_expire(self, tmp_path, mock_redis):
        from sessions.registry import SessionRegistry
        from sessions.registry import SessionState
        reg = SessionRegistry(mock_redis)
        reg.create_session(
            session_id="s4", container_id="c4", user_id="u4",
            expires_at=(datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
            image="python:3.11-slim",
        )
        reg.update_state("s4", SessionState.EXPIRED)
        session = reg.get_session("s4")
        assert "stopped_at" in session


# ---------------------------------------------------------------------------
# MetricsCollector
# ---------------------------------------------------------------------------

class TestMetricsCollector:
    def test_records_execution_to_jsonl(self, tmp_path):
        from metrics.collector import MetricsCollector, ExecutionMetrics
        collector = MetricsCollector(tmp_path)
        collector.record_execution(ExecutionMetrics(
            session_id="s1", language="python", exit_code=0,
            duration_ms=42.5, stdout_bytes=100, stderr_bytes=0,
        ))
        lines = (tmp_path / "metrics.jsonl").read_text().strip().splitlines()
        assert len(lines) == 1
        record = json.loads(lines[0])
        assert record["type"] == "sandbox.code_executed"
        assert record["session_id"] == "s1"
        assert record["duration_ms"] == 42.5
        assert record["exit_code"] == 0

    def test_records_session_to_jsonl(self, tmp_path):
        from metrics.collector import MetricsCollector, SessionMetrics
        collector = MetricsCollector(tmp_path)
        collector.record_session(SessionMetrics(
            session_id="s2", user_id="u2",
            active_minutes=15.3, final_state="STOPPED", image="python:3.11-slim",
        ))
        lines = (tmp_path / "metrics.jsonl").read_text().strip().splitlines()
        assert len(lines) == 1
        record = json.loads(lines[0])
        assert record["type"] == "sandbox.session_stopped"
        assert record["active_minutes"] == 15.3

    def test_multiple_records_appended(self, tmp_path):
        from metrics.collector import MetricsCollector, ExecutionMetrics
        collector = MetricsCollector(tmp_path)
        for i in range(5):
            collector.record_execution(ExecutionMetrics(
                session_id=f"s{i}", language="bash", exit_code=0,
                duration_ms=float(i * 10), stdout_bytes=0, stderr_bytes=0,
            ))
        lines = (tmp_path / "metrics.jsonl").read_text().strip().splitlines()
        assert len(lines) == 5

    def test_execution_succeeded_property(self):
        from metrics.collector import ExecutionMetrics
        assert ExecutionMetrics("s", "python", 0, 10.0, 100, 0).succeeded is True
        assert ExecutionMetrics("s", "python", 1, 10.0, 0, 50).succeeded is False
