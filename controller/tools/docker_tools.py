"""Wrapper around Docker SDK for container operations."""

# Note: avoid subprocess/docker CLI usage; use docker-py when required.
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import docker

from core.logger import get_logger
from core.state_machine import SessionState
from core.session_registry import SessionRegistry


class DockerSessionManager:
    def __init__(self, workspace_root: Path):
        self.client = docker.DockerClient(
            base_url="unix:///var/run/docker.sock",
            version="auto"
        )
        # registry lives next to the workspace so tests can run without /audit
        audit_path = workspace_root.parent / "audit" / "session_registry.json"
        self.registry = SessionRegistry(audit_path)
        self.workspace_root = workspace_root
        self.logger = get_logger(self.__class__.__name__)

    from typing import Optional

    def create_session(
        self,
        user_id: str,
        image: Optional[str] = None,
        ttl_minutes: int = 60,
    ) -> str:
        session_id = str(uuid.uuid4())
        session_workspace = self.workspace_root / session_id
        session_workspace.mkdir(parents=True, exist_ok=True)

        expires_at = datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)

        # set a sensible default if caller didn't specify any image
        if not image:
            image = "python:3.11-slim"

        # For built images, run from /app; for base images, run from session workspace
        if image.startswith("engine-image-"):
            working_dir = "/app"
        else:
            working_dir = f"/workspace/{session_id}"

        container = self.client.containers.run(
            image=image,
            name=f"ai-session-{session_id}",
            detach=True,
            tty=True,
            stdin_open=True,
            volumes={
                str(self.workspace_root): {
                    "bind": "/workspace",
                    "mode": "rw",
                }
            },
            working_dir=working_dir,
            mem_limit="512m",
            nano_cpus=500_000_000,
            auto_remove=False,
            labels={
                "ai.engine.managed": "true",
                "ai.engine.session_id": session_id,
                "ai.engine.user_id": user_id,
            },
        )

        self.logger.info(
            "session_created",
            extra={
                "event": "session_created",
                "session_id": session_id,
                "container_id": container.id,
                "user_id": user_id,
                "expires_at": expires_at.isoformat(),
            },
        )

        self.registry.create_session(
            session_id=session_id,
            container_id=container.id,
            user_id=user_id,
            expires_at=expires_at.isoformat(),
            image=image,
        )

        return session_id

    def stop_session(self, session_id: str) -> None:
        containers = self.client.containers.list(
            all=True,
            filters={"label": f"ai.engine.session_id={session_id}"},
        )

        if not containers:
            raise ValueError("Session container not found")

        container = containers[0]
        container.stop()
        container.remove()

        self.logger.info(
            "session_stopped",
            extra={
                "event": "session_stopped",
                "session_id": session_id,
                "container_id": container.id,
            },
        )

        self.registry.update_state(session_id, SessionState.STOPPED)

    def restart_session(self, session_id: str) -> None:
        """Bring a session back up using whatever image is currently stored.

        Unlike the old implementation, this will happily restart a running
        session by stopping the existing container first.  This is used by
        :meth:`build_image` when the workspace has been rebuilt.
        """
        session = self.registry.get_session(session_id)
        if not session:
            raise ValueError("Session not found")

        # if container is still running, stop it first so we can replace it
        if session["state"] == SessionState.RUNNING.name:
            try:
                self.stop_session(session_id)
            except Exception:
                # continue even if stop fails; we will overwrite anyway
                pass

        session_workspace = self.workspace_root / session_id
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=60)

        # choose working directory according to image prefix
        if session["image"].startswith("engine-image-"):
            working_dir = "/app"
        else:
            working_dir = f"/workspace/{session_id}"

        container = self.client.containers.run(
            image=session["image"],
            name=f"ai-session-{session_id}",
            detach=True,
            tty=True,
            stdin_open=True,
            volumes={
                str(self.workspace_root): {
                    "bind": "/workspace",
                    "mode": "rw",
                }
            },
            working_dir=working_dir,
            mem_limit="512m",
            nano_cpus=500_000_000,
            auto_remove=False,
            labels={
                "ai.engine.managed": "true",
                "ai.engine.session_id": session_id,
                "ai.engine.user_id": session["user_id"],
            },
        )

        self.registry.update_container_id(session_id, container.id)
        self.registry.update_state(session_id, SessionState.RUNNING)
        self.registry.update_expires_at(session_id, expires_at.isoformat())

        self.logger.info(
            "session_restarted",
            extra={
                "event": "session_restarted",
                "session_id": session_id,
                "container_id": container.id,
                "user_id": session["user_id"],
                "expires_at": expires_at.isoformat(),
            },
        )

    def export_image(self, image_tag: str, output_path: Path) -> None:
        image = self.client.images.get(image_tag)

        with open(output_path, "wb") as f:
            for chunk in image.save(named=True):
                f.write(chunk)

        self.logger.info(
            "image_exported",
            extra={
                "event": "image_exported",
                "image_tag": image_tag,
                "output_path": str(output_path),
            },
        )

    from typing import Optional

    def build_image(self, session_id: str, tag: Optional[str] = None) -> str:
        """Build a Docker image from the workspace Dockerfile.

        After the image is built we automatically restart the associated
        session container so that users don't have to call a separate rebuild
        API.  This makes the workflow identical for first build and subsequent
        rebuilds.
        """
        # perform the build (updates registry.image)
        for _ in self.build_image_with_logs(session_id, tag):
            pass
        image_tag = tag if tag else f"engine-image-{session_id}:latest"
        # restart the session with the new image; ignore errors if already
        # stopped, since build may be invoked on a fresh session
        try:
            self.restart_session(session_id)
        except Exception:
            pass
        return image_tag

    def build_image_with_logs(self, session_id: str, tag: Optional[str] = None):
        """Build an image and yield log lines as they appear.

        Yields text output from docker build. After completion the yielded
        sequence ends with the final tag string.
        """

        session_workspace = self.workspace_root / session_id
        dockerfile_path = session_workspace / "Dockerfile"
        
        if not dockerfile_path.exists():
            raise FileNotFoundError(f"Dockerfile not found in workspace {session_id}")
        
        if tag is None:
            tag = f"engine-image-{session_id}:latest"

        self.logger.info(
            "image_build_start",
            extra={
                "event": "image_build_start",
                "session_id": session_id,
                "tag": tag,
                "build_context": str(session_workspace),
            },
        )

        try:
            # use low-level API to get build output generator
            build_kwargs = {
                "path": str(session_workspace),
                "tag": tag,
                "dockerfile": "Dockerfile",
                "rm": True,
                "decode": True,
            }
            stream = self.client.api.build(**build_kwargs)

            for chunk in stream:
                # chunk is a dict with 'stream' or 'error' keys
                if isinstance(chunk, dict):
                    if 'stream' in chunk:
                        line = chunk['stream']
                    elif 'error' in chunk:
                        line = chunk['error']
                    else:
                        line = str(chunk)
                else:
                    line = str(chunk)
                yield line

            # update registry after successful build
            try:
                self.registry.update_image(session_id, tag)
            except Exception:
                self.logger.warning("failed_to_update_registry_image", extra={"session_id": session_id, "tag": tag})

            self.logger.info(
                "image_build_success",
                extra={
                    "event": "image_build_success",
                    "session_id": session_id,
                    "tag": tag,
                },
            )

            yield tag

        except Exception as e:
            self.logger.error(
                "image_build_failed",
                extra={
                    "event": "image_build_failed",
                    "session_id": session_id,
                    "tag": tag,
                    "error": str(e),
                },
            )
            raise

    def get_logs(self, session_id: str) -> str:
        """Retrieve logs from a session container."""
        
        containers = self.client.containers.list(
            all=True,
            filters={"label": f"ai.engine.session_id={session_id}"},
        )
        
        if not containers:
            raise ValueError(f"No container found for session {session_id}")
        
        container = containers[0]
        logs = container.logs().decode()
        
        self.logger.info(
            "logs_retrieved",
            extra={
                "event": "logs_retrieved",
                "session_id": session_id,
                "container_id": container.id,
            },
        )
        
        return logs