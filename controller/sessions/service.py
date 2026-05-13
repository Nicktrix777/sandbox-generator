"""
sessions/service.py — Session business logic.

Owns: create, stop, restart, list sessions.
Depends on: DockerManager, SessionRegistry, MetricsCollector.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

from infrastructure.logging import get_logger, mask_user_id
from sessions.registry import SessionRegistry
from sessions.reaper import SessionReaper
from metrics.collector import MetricsCollector, SessionMetrics


class SessionNotFoundError(Exception):
    """Raised when an operation references a missing session."""


class SessionService:
    def __init__(
        self,
        registry: SessionRegistry,
        docker,           # DockerSessionManager — imported lazily to avoid circular
        metrics: MetricsCollector,
        redis_bus = None,
    ):
        self.registry = registry
        self.docker = docker
        self.metrics = metrics
        self.redis_bus = redis_bus
        self.logger = get_logger(self.__class__.__name__)
        self._reaper: Optional[SessionReaper] = None

    def start_reaper(self, interval_seconds: int = 60) -> None:
        self._reaper = SessionReaper(
            registry=self.registry,
            interval_seconds=interval_seconds,
        )
        t = threading.Thread(
            target=self._reaper.run,
            daemon=True,
            name="session-reaper-thread",
        )
        t.start()
        self.logger.info(
            "session_reaper_started",
            extra={"event": "session_reaper_started"},
        )

    def run_reaper_once(self) -> list[str]:
        if self._reaper is None:
            self._reaper = SessionReaper(registry=self.registry)
        return self._reaper.run_once()

    # ------------------------------------------------------------------

    def create_session(
        self,
        user_id: str,
        image: Optional[str] = None,
        ttl_minutes: int = 60,
        git_token: Optional[str] = None,
    ) -> str:
        # user_id is masked by PiiScrubber — safe to pass in extra
        self.logger.info(
            "create_session_request",
            extra={
                "event": "create_session_request",
                "user_id": user_id,       # PiiScrubber masks this automatically
                "ttl_minutes": ttl_minutes,
                "has_git_token": git_token is not None,
            },
        )
        session_id = self.docker.create_session(
            user_id=user_id, image=image, ttl_minutes=ttl_minutes
        )

        if git_token:
            from infrastructure.credential_manager import CredentialManager
            cred_mgr = CredentialManager(self.registry.redis)
            cred_mgr.store_credentials(session_id, git_token=git_token)

        if self.redis_bus:
            self.redis_bus.emit_event("sandbox.session.created", {
                "session_id": session_id,
                "user_id": mask_user_id(user_id),   # pre-mask before going into Redis payload
                "image": image or "mcr.microsoft.com/devcontainers/universal:latest"
            })
        self.logger.info(
            "session_created",
            extra={"event": "session_created", "session_id": session_id},
        )
        return session_id

    def set_env(self, session_id: str, env_vars: dict[str, str]) -> None:
        self._ensure(session_id)
        self.registry.set_env(session_id, env_vars)
        # Log only var names — never values (they may be secrets)
        self.logger.info(
            "session_env_set",
            extra={
                "event": "session_env_set",
                "session_id": session_id,
                "var_names": list(env_vars.keys()),
            },
        )

    def stop_session(self, session_id: str) -> None:
        self._ensure(session_id)
        active_minutes = self.registry.get_active_minutes(session_id)
        session = self.registry.get_session(session_id)
        self.docker.stop_session(session_id)

        from infrastructure.credential_manager import CredentialManager
        cred_mgr = CredentialManager(self.registry.redis)
        cred_mgr.delete_credentials(session_id)

        self.metrics.record_session({
            "session_id": session_id,
            "user_id": session.get("user_id", ""),
            "active_minutes": active_minutes,
            "final_state": "STOPPED",
            "image": session.get("image", "")
        })
        if self.redis_bus:
            self.redis_bus.emit_event("sandbox.session.stopped", {
                "session_id": session_id,
                "active_minutes": active_minutes
            })
        self.logger.info(
            "session_stopped",
            extra={
                "event": "session_stopped",
                "session_id": session_id,
                "active_minutes": active_minutes,
            },
        )

    def restart_session(self, session_id: str) -> None:
        self._ensure(session_id)
        self.docker.restart_session(session_id)
        self.logger.info(
            "session_restarted",
            extra={"event": "session_restarted", "session_id": session_id},
        )

    def list_sessions(self) -> dict:
        return self.registry.list_sessions()

    def get_session(self, session_id: str) -> dict:
        self._ensure(session_id)
        return self.registry.get_session(session_id)

    def _ensure(self, session_id: str) -> None:
        if not self.registry.get_session(session_id):
            raise SessionNotFoundError(f"session {session_id} not found")
