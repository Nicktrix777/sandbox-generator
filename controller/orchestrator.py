from __future__ import annotations

import os
from pathlib import Path
import threading

from core.logger import get_logger
from core.filesystem import SecureFilesystem, FilesystemSecurityError
from core.session_registry import SessionRegistry
from core.session_reaper import SessionReaper
from tools.docker_tools import DockerSessionManager
from tools.patch_engine import PatchEngine
from tools.sandbox import Sandbox


LOGGER = get_logger(__name__)


class SessionNotFoundError(Exception):
    """Raised when an operation is requested for a missing session."""


class RuntimeOrchestrator:

    def __init__(self):
        self.logger = get_logger(self.__class__.__name__)

        # workspace and audit locations come from environment; tests override
        workspace_root = Path(os.environ.get("WORKSPACE_PATH", "/workspace"))
        audit_root = Path(os.environ.get("AUDIT_PATH", "/audit"))

        self.fs = SecureFilesystem(workspace_root)

        registry_path = audit_root / "session_registry.json"
        self.registry = SessionRegistry(registry_path)

        self.docker = DockerSessionManager(workspace_root)
        # ensure both components share the same registry file
        self.docker.registry = self.registry

        # patch engine works on top of the same filesystem
        self.patch_engine = PatchEngine(self.fs)

        # sandbox works on host when workspace_root provided (no docker)
        self.sandbox = Sandbox(workspace_path=workspace_root)

        self.reaper = SessionReaper(
            registry=self.registry,
            interval_seconds=60,
        )

    # ------------------------------------------------
    # lifecycle
    # ------------------------------------------------

    def start(self):
        # fire-and-forget background thread for reaper; should not block
        reaper_thread = threading.Thread(
            target=self.reaper.run,
            daemon=True,
            name="session-reaper-thread",
        )

        reaper_thread.start()

        self.logger.info(
            "session_reaper_background_started",
            extra={"event": "session_reaper_background_started"},
        )

    def run_reaper_once(self):
        return self.reaper.run_once()

    def system_health(self) -> dict:
        # minimal check; could extend with component diagnostics
        return {"healthy": True}

    # ------------------------------------------------
    # sessions
    # ------------------------------------------------

    from typing import Optional

    def create_session(self, user_id: str, image: Optional[str] = None, ttl_minutes: int = 60) -> str:
        """Create a new container session.  Params forwarded to DockerSessionManager."""

        self.logger.info(
            "create_session_request",
            extra={"event": "create_session_request", "user_id": user_id, "image": image, "ttl": ttl_minutes},
        )

        session_id = self.docker.create_session(user_id=user_id, image=image, ttl_minutes=ttl_minutes)
        # docker manager already registers the session
        return session_id

    def stop_session(self, session_id: str) -> None:
        """Terminate a running session."""

        self._ensure_session(session_id)
        self.docker.stop_session(session_id)

    def restart_session(self, session_id: str) -> None:
        """Restart a stopped or expired session."""

        self._ensure_session(session_id)
        self.docker.restart_session(session_id)

    def list_sessions(self):
        return self.registry.list_sessions()

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------

    def _ensure_session(self, session_id: str) -> None:
        if not self.registry.get_session(session_id):
            raise SessionNotFoundError(f"session {session_id} not found")

    # ------------------------------------------------
    # filesystem
    # ------------------------------------------------

    def read_file(self, session_id: str, path: str) -> str:
        self._ensure_session(session_id)
        logical = Path(session_id) / Path(path)
        return self.fs.read_file(str(logical))

    def write_file(self, session_id: str, path: str, content: str) -> None:
        self._ensure_session(session_id)
        logical = Path(session_id) / Path(path)
        self.fs.write_file(str(logical), content)

    def delete_file(self, session_id: str, path: str) -> None:
        self._ensure_session(session_id)
        logical = Path(session_id) / Path(path)
        self.fs.delete_file(str(logical))

    def list_files(self, session_id: str, path: str = "") -> list[str]:
        """Return a list of entries under the given session-relative path."""
        self._ensure_session(session_id)
        base = (self.fs.workspace_root / session_id / path).resolve()
        # ensure base still within workspace
        try:
            base.relative_to(self.fs.workspace_root / session_id)
        except Exception:
            raise FilesystemSecurityError(f"path escapes session workspace: {path}")
        if not base.exists():
            raise FileNotFoundError(f"{base} does not exist")
        if not base.is_dir():
            raise NotADirectoryError(f"{base} is not a directory")
        return [p.name for p in base.iterdir()]

    # ------------------------------------------------
    # patch engine
    # ------------------------------------------------

    def apply_patch(self, session_id: str, file_path: str, diff: str) -> None:
        self._ensure_session(session_id)
        logical = Path(session_id) / Path(file_path)
        self.patch_engine.apply_patch(str(logical), diff)

    def dry_run_patch(self, session_id: str, file_path: str, diff: str) -> str:
        self._ensure_session(session_id)
        logical = Path(session_id) / Path(file_path)
        return self.patch_engine.dry_run(str(logical), diff)

    # ------------------------------------------------
    # sandbox
    # ------------------------------------------------

    def run_python(self, session_id: str, code: str) -> str:
        self._ensure_session(session_id)
        result = self.sandbox.execute(workspace_id=session_id, language="python", command=code)
        return result.get("output", "")

    def run_bash(self, session_id: str, command: str) -> str:
        self._ensure_session(session_id)
        result = self.sandbox.execute(workspace_id=session_id, language="bash", command=command)
        return result.get("output", "")

    # ------------------------------------------------
    # docker operations
    # ------------------------------------------------

    def build_image(self, session_id: str) -> str:
        """Build a Docker image from workspace Dockerfile."""
        self._ensure_session(session_id)
        return self.docker.build_image(session_id)

    def build_image_stream(self, session_id: str):
        """Return a generator yielding build log lines and restart the session.

        After the build completes the session container is restarted so the
        user doesn't have to make a separate call.
        """
        self._ensure_session(session_id)

        def gen():
            for line in self.docker.build_image_with_logs(session_id):
                yield line
            # restart session after build
            try:
                self.docker.restart_session(session_id)
            except Exception:
                pass

        return gen()


    def get_session_logs(self, session_id: str) -> str:
        """Retrieve logs from a session container."""
        self._ensure_session(session_id)
        return self.docker.get_logs(session_id)


# lazily initialized global orchestrator instance
_orchestrator: RuntimeOrchestrator | None = None

def get_orchestrator() -> RuntimeOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = RuntimeOrchestrator()
    return _orchestrator
