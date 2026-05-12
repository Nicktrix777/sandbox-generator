"""
sessions/reaper.py — Background session expiry reaper.

Runs as a daemon thread; calls run_once() on a configurable interval.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from infrastructure.logging import get_logger
from sessions.models import SessionState

if TYPE_CHECKING:
    from sessions.registry import SessionRegistry
    import docker


class SessionReaper:
    def __init__(
        self,
        registry: "SessionRegistry",
        interval_seconds: int = 60,
    ):
        self.registry = registry
        self.interval = interval_seconds
        self.logger = get_logger(self.__class__.__name__)
        self._docker_client = None

    def _get_docker(self) -> "docker.DockerClient":
        if self._docker_client is None:
            from execution.docker_client import make_docker_client
            self._docker_client = make_docker_client()
        return self._docker_client

    def run(self):
        """Loop forever — designed to run as a daemon thread."""
        while True:
            self.run_once()
            time.sleep(self.interval)

    def run_once(self) -> list[str]:
        """Inspect all sessions, expire stale ones. Returns list of expired IDs."""
        now = datetime.now(timezone.utc)
        sessions = self.registry.list_sessions()
        expired = []

        for session_id, data in sessions.items():
            if data.get("state") not in (SessionState.RUNNING.name,):
                continue

            expires_str = data.get("expires_at", "")
            if not expires_str:
                continue

            try:
                expires_at = datetime.fromisoformat(expires_str)
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=timezone.utc)
            except ValueError:
                continue

            if now >= expires_at:
                self._expire_session(session_id, data)
                expired.append(session_id)

        self.logger.debug(
            "reaper_tick",
            extra={
                "event": "reaper_tick",
                "sessions_scanned": len(sessions),
                "expired_count": len(expired),
            },
        )
        return expired

    def _expire_session(self, session_id: str, data: dict):
        container_id = data.get("container_id")
        self.logger.info(
            "expiring_session",
            extra={"event": "expiring_session", "session_id": session_id},
        )
        if container_id:
            try:
                client = self._get_docker()
                container = client.containers.get(container_id)
                container.stop(timeout=5)
                container.remove(force=True)
            except Exception as exc:
                self.logger.warning(
                    "container_cleanup_failed",
                    extra={
                        "event": "container_cleanup_failed",
                        "session_id": session_id,
                        "error": str(exc),
                    },
                )
        try:
            self.registry.update_state(session_id, SessionState.EXPIRED)
        except Exception as exc:
            self.logger.error(
                "registry_state_update_failed",
                extra={
                    "event": "registry_state_update_failed",
                    "session_id": session_id,
                    "error": str(exc),
                },
            )