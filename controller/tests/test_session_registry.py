from pathlib import Path
import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from controller.core.session_registry import SessionRegistry
from controller.core.state_machine import SessionState


def test_create_session(tmp_path):

    registry_file = tmp_path / "registry.json"

    registry = SessionRegistry(registry_file)

    registry.create_session(
        session_id="test-session",
        container_id="container123",
        user_id="user1",
        expires_at="2030-01-01T00:00:00Z",
        image="python:3.11-slim"
    )

    session = registry.get_session("test-session")

    assert session["container_id"] == "container123"
    assert session["user_id"] == "user1"
    assert session["state"] == SessionState.RUNNING.name


def test_update_state(tmp_path):

    registry_file = tmp_path / "registry.json"

    registry = SessionRegistry(registry_file)

    registry.create_session(
        session_id="abc",
        container_id="cid",
        user_id="user1",
        expires_at="2030-01-01T00:00:00Z",
        image="python:3.11-slim"
    )

    registry.update_state("abc", SessionState.STOPPED)

    session = registry.get_session("abc")

    assert session["state"] == SessionState.STOPPED.name