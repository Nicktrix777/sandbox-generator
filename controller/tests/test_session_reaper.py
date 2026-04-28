from pathlib import Path
from datetime import datetime, timezone, timedelta

import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from controller.core.session_registry import SessionRegistry
from controller.core.session_reaper import SessionReaper


def test_reaper_cleans_expired_sessions(tmp_path):

    registry_file = tmp_path / "registry.json"
    registry = SessionRegistry(registry_file)

    expired_time = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()

    registry.create_session(
        session_id="expired-session",
        container_id="fake-container",
        user_id="user",
        expires_at=expired_time,
        image="python:3.11-slim"
    )

    reaper = SessionReaper(registry)

    reaper.run_once()

    session = registry.get_session("expired-session")

    assert session["state"] == "EXPIRED"