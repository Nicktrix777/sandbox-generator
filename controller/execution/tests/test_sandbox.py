"""
execution/tests/test_sandbox.py — Unit tests for Sandbox execution.
Migrated from tests/test_metrics.py (sandbox section).
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import pytest
from execution.sandbox import Sandbox


@pytest.fixture
def sb(tmp_path):
    return Sandbox(workspace_path=tmp_path)


def test_duration_ms_present(sb):
    result = sb.execute("ws1", "python", 'print("ok")')
    assert result["duration_ms"] >= 0


def test_exit_code_zero_on_success(sb):
    result = sb.execute("ws1", "python", 'print("ok")')
    assert result["exit_code"] == 0


def test_exit_code_nonzero_on_failure(sb):
    result = sb.execute("ws1", "python", 'import sys; sys.exit(42)')
    assert result["exit_code"] == 42


def test_stdout_bytes_counted(sb):
    result = sb.execute("ws1", "python", 'print("hello")')
    assert result["stdout_bytes"] > 0


def test_stderr_bytes_counted(sb):
    result = sb.execute("ws1", "python", 'import sys; print("err", file=sys.stderr)')
    assert result["stderr_bytes"] > 0


def test_language_echoed(sb):
    result = sb.execute("ws1", "bash", 'echo hi')
    assert result["language"] == "bash"


def test_workspace_id_echoed(sb):
    result = sb.execute("my-session", "python", 'pass')
    assert result["workspace_id"] == "my-session"


def test_unsupported_language_raises(sb):
    with pytest.raises(ValueError, match="Unsupported language"):
        sb.execute("ws1", "ruby", 'puts "hi"')


def test_bash_nonzero_exit(sb):
    result = sb.execute("ws1", "bash", 'exit 1')
    assert result["exit_code"] == 1
