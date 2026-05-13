"""
execution/docker_manager.py — Manages Docker session containers.

Connects to dind via TLS in production; uses make_docker_client() so
tests can inject a mock without ever needing a live daemon.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from infrastructure.logging import get_logger
from infrastructure.sharding import get_workspace_path
from sessions.models import SessionState


class DockerSessionManager:
    DEFAULT_IMAGE = "alpine:latest"
    CONTAINER_PREFIX = "ai-session-"
    IMAGE_PREFIX = "engine-image-"

    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root
        self.logger = get_logger(self.__class__.__name__)
        self._client = None
        self.registry = None  # injected by the service layer

    def _docker(self):
        if self._client is None:
            from execution.docker_client import make_docker_client
            self._client = make_docker_client()
        return self._client

    # ------------------------------------------------------------------
    # session lifecycle
    # ------------------------------------------------------------------

    def create_session(
        self,
        user_id: str,
        image: Optional[str] = None,
        ttl_minutes: int = 60,
    ) -> str:
        session_id = str(uuid.uuid4())
        image = image or self.DEFAULT_IMAGE
        container_name = f"{self.CONTAINER_PREFIX}{session_id}"

        session_workspace = Path(get_workspace_path(session_id, str(self.workspace_root)))
        session_workspace.mkdir(parents=True, exist_ok=True)

        container = self._docker().containers.run(
            image,
            name=container_name,
            detach=True,
            volumes={
                str(session_workspace): {
                    "bind": f"/workspace/{session_id}",
                    "mode": "rw",
                }
            },
            working_dir=f"/workspace/{session_id}",
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            mem_limit="512m",
            cpu_period=100000,
            cpu_quota=50000,
            pids_limit=256,
            command="sh -c 'apk update && apk add --no-cache git bash && tail -f /dev/null'",
        )

        expires_at = (
            datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)
        ).isoformat()

        if self.registry:
            self.registry.create_session(
                session_id=session_id,
                container_id=container.id,
                user_id=user_id,
                expires_at=expires_at,
                image=image,
            )

        self.logger.info(
            "session_created",
            extra={
                "event": "session_created",
                "session_id": session_id,
                "container_id": container.id,
                "image": image,
            },
        )
        return session_id

    def stop_session(self, session_id: str) -> None:
        if not self.registry:
            raise RuntimeError("DockerSessionManager has no registry")
        session = self.registry.get_session(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found")

        container_id = session.get("container_id")
        if container_id:
            try:
                container = self._docker().containers.get(container_id)
                container.stop(timeout=5)
                container.remove(force=True)
            except Exception as exc:
                self.logger.warning(
                    "stop_container_failed",
                    extra={"event": "stop_container_failed", "error": str(exc)},
                )

        self.registry.update_state(session_id, SessionState.STOPPED)

    def restart_session(self, session_id: str) -> None:
        if not self.registry:
            raise RuntimeError("DockerSessionManager has no registry")
        session = self.registry.get_session(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found")

        session_workspace = Path(get_workspace_path(session_id, str(self.workspace_root)))
        container = self._docker().containers.run(
            session["image"],
            name=f"{self.CONTAINER_PREFIX}{session_id}",
            detach=True,
            volumes={
                str(session_workspace): {
                    "bind": f"/workspace/{session_id}",
                    "mode": "rw",
                }
            },
            working_dir=f"/workspace/{session_id}",
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            mem_limit="512m",
            cpu_period=100000,
            cpu_quota=50000,
            pids_limit=256,
            command="sh -c 'apk update && apk add --no-cache git bash && tail -f /dev/null'",
        )
        self.registry.update_container_id(session_id, container.id)
        self.registry.update_state(session_id, SessionState.RUNNING)

    def exec_run_stream(self, session_id: str, command: str, workdir: str = "."):
        if not self.registry:
            raise RuntimeError("DockerSessionManager has no registry")
        session = self.registry.get_session(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found")

        container = self._docker().containers.get(session["container_id"])
        
        # Calculate full absolute workdir
        base_dir = f"/workspace/{session_id}"
        if workdir.startswith("/"):
            exec_workdir = workdir
        else:
            exec_workdir = f"{base_dir}/{workdir}" if workdir != "." else base_dir
            
        env_vars = self.registry.get_env(session_id) if self.registry else {}
        env_list = [f"{k}={v}" for k, v in env_vars.items()]
            
        exec_id = self._docker().api.exec_create(
            container.id,
            cmd=["bash", "-c", command],
            workdir=exec_workdir,
            environment=env_list,
            stdout=True,
            stderr=True
        )
        
        output_stream = self._docker().api.exec_start(exec_id, stream=True)
        for chunk in output_stream:
            if chunk:
                yield chunk.decode('utf-8', errors='replace')

    # ------------------------------------------------------------------
    # docker build / export
    # ------------------------------------------------------------------

    def build_image(self, session_id: str) -> str:
        if not self.registry:
            raise RuntimeError("DockerSessionManager has no registry")
        session_workspace = Path(get_workspace_path(session_id, str(self.workspace_root)))
        tag = f"{self.IMAGE_PREFIX}{session_id}:latest"
        self._docker().images.build(path=str(session_workspace), tag=tag)
        if self.registry:
            session = self.registry.get_session(session_id)
            if session:
                self.registry.redis.hset(f"session:{session_id}", "image", tag)
        return tag

    def build_image_with_logs(self, session_id: str):
        session_workspace = Path(get_workspace_path(session_id, str(self.workspace_root)))
        tag = f"{self.IMAGE_PREFIX}{session_id}:latest"
        _, logs = self._docker().images.build(
            path=str(session_workspace), tag=tag
        )
        for chunk in logs:
            line = chunk.get("stream", "")
            if line:
                yield line

    def export_image(self, image_tag: str, export_path: Path) -> None:
        image = self._docker().images.get(image_tag)
        export_path.parent.mkdir(parents=True, exist_ok=True)
        with open(export_path, "wb") as f:
            for chunk in image.save():
                f.write(chunk)

    def get_logs(self, session_id: str) -> str:
        if not self.registry:
            raise RuntimeError("DockerSessionManager has no registry")
        session = self.registry.get_session(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found")
        container = self._docker().containers.get(session["container_id"])
        return container.logs().decode()