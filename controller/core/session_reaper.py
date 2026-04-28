from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

import docker

from core.logger import get_logger
from core.session_registry import SessionRegistry
from core.state_machine import SessionState


class SessionReaper:
    """
    Periodically scans the session registry and cleans up expired sessions.
    """

    def __init__(
        self,
        registry: SessionRegistry | Path = Path("/audit/session_registry.json"),
        interval_seconds: int = 60,
    ):
        # allow either a path or an existing registry instance.  We avoid strict
        # isinstance checks because tests and other code may import the class via
        # different module paths (e.g. controller.core.session_registry vs
        # core.session_registry), which would make isinstance fail even though the
        # object behaves like a registry.  Instead we use duck typing.
        if isinstance(registry, SessionRegistry) or hasattr(registry, "list_sessions"):
            self.registry = registry  # type: ignore
        else:
            self.registry = SessionRegistry(registry)

        self.interval_seconds = interval_seconds
        self.logger = get_logger(self.__class__.__name__)

        self.client = docker.DockerClient(
            base_url="unix:///var/run/docker.sock",
            version="auto",
        )

    def run(self):
        """Start the periodic cleanup loop."""
        self.logger.info(
            "session_reaper_started",
            extra={"event": "session_reaper_started", "interval": self.interval_seconds},
        )

        while True:
            try:
                self._cleanup_cycle()
            except Exception as e:
                self.logger.error(
                    "session_reaper_cycle_error",
                    extra={"event": "session_reaper_cycle_error", "error": str(e)},
                )

            time.sleep(self.interval_seconds)

    def run_once(self):
        """Run a single cleanup cycle (used by tests)."""
        self._cleanup_cycle()

    def _cleanup_cycle(self):
        """Single cleanup pass."""
        sessions = self.registry.list_sessions()
        now = datetime.now(timezone.utc)

        for session_id, data in sessions.items():
            try:
                self._evaluate_session(session_id, data, now)
            except Exception as e:
                self.logger.error(
                    "session_reaper_session_error",
                    extra={
                        "event": "session_reaper_session_error",
                        "session_id": session_id,
                        "error": str(e),
                    },
                )

    def _evaluate_session(self, session_id: str, data: dict, now: datetime):
        state = data.get("state")
        expires_at_str = data.get("expires_at")

        if not expires_at_str:
            return

        expires_at = datetime.fromisoformat(expires_at_str)

        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if state != SessionState.RUNNING.name:
            return

        if now < expires_at:
            return

        container_id = data.get("container_id")

        self._terminate_container(session_id, container_id)

        self.registry.update_state(session_id, SessionState.EXPIRED)

        self.logger.info(
            "session_expired_cleaned",
            extra={
                "event": "session_expired_cleaned",
                "session_id": session_id,
                "container_id": container_id,
            },
        )

    def _terminate_container(self, session_id: str, container_id: str):
        try:
            container = self.client.containers.get(container_id)
        except docker.errors.NotFound:
            self.logger.info(
                "session_container_missing",
                extra={
                    "event": "session_container_missing",
                    "session_id": session_id,
                    "container_id": container_id,
                },
            )
            return

        try:
            container.stop(timeout=5)
        except docker.errors.APIError:
            pass

        try:
            container.remove()
        except docker.errors.APIError:
            pass