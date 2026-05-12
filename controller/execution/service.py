"""
execution/service.py — Code execution and Docker build logic.

Owns: run_bash, build_image, get_logs.
Depends on: Sandbox, DockerManager, MetricsCollector, SessionService.
"""
from __future__ import annotations

from infrastructure.logging import get_logger
from execution.sandbox import Sandbox
from metrics.collector import MetricsCollector, ExecutionMetrics

# Max characters of a command logged at INFO level (security + noise reduction)
_COMMAND_PREVIEW_MAX = 120


class ExecutionService:
    def __init__(
        self,
        sandbox: Sandbox,
        docker,              # DockerSessionManager
        metrics: MetricsCollector,
        session_service,     # SessionService
        redis_bus,           # RedisBus
    ):
        self.sandbox = sandbox
        self.docker = docker
        self.metrics = metrics
        self.sessions = session_service
        self.redis_bus = redis_bus
        self.logger = get_logger(self.__class__.__name__)

    def run_bash(self, session_id: str, command: str) -> str:
        self.sessions._ensure(session_id)
        job_id = self.redis_bus.publish_job(
            queue_name="sandbox_execution_jobs",
            session_id=session_id,
            action="run_bash",
            payload={"command": command}
        )
        self.logger.info(
            "execution_job_dispatched",
            extra={
                "event": "execution_job_dispatched",
                "session_id": session_id,
                "action": "run_bash",
                "job_id": job_id,
                "command_preview": command[:_COMMAND_PREVIEW_MAX],
            },
        )
        return job_id

    def run_exec(self, session_id: str, command: str, timeout: int = 120, workdir: str = ".") -> str:
        self.sessions._ensure(session_id)
        job_id = self.redis_bus.publish_job(
            queue_name="sandbox_execution_jobs",
            session_id=session_id,
            action="run_exec",
            payload={"command": command, "timeout": timeout, "workdir": workdir}
        )
        self.logger.info(
            "execution_job_dispatched",
            extra={
                "event": "execution_job_dispatched",
                "session_id": session_id,
                "action": "run_exec",
                "job_id": job_id,
                "command_preview": command[:_COMMAND_PREVIEW_MAX],
                "timeout": timeout,
                "workdir": workdir,
            },
        )
        return job_id

    def build_image(self, session_id: str) -> str:
        self.sessions._ensure(session_id)
        job_id = self.redis_bus.publish_job(
            queue_name="sandbox_execution_jobs",
            session_id=session_id,
            action="build_image",
            payload={}
        )
        self.logger.info(
            "execution_job_dispatched",
            extra={
                "event": "execution_job_dispatched",
                "session_id": session_id,
                "action": "build_image",
                "job_id": job_id,
            },
        )
        return job_id

    def get_job(self, job_id: str) -> dict | None:
        return self.redis_bus.get_job(job_id)

    def cancel_job(self, job_id: str) -> None:
        job = self.redis_bus.get_job(job_id)
        if not job:
            self.logger.warning(
                "execution_cancel_job_not_found",
                extra={"event": "execution_cancel_job_not_found", "job_id": job_id},
            )
            raise ValueError("Job not found")
        if job["status"] in ("completed", "failed"):
            raise ValueError(f"Cannot cancel job in {job['status']} state")
        self.redis_bus.update_job(job_id, status="cancelled")
        self.logger.info(
            "execution_job_cancelled",
            extra={"event": "execution_job_cancelled", "job_id": job_id},
        )

    def get_session_logs(self, session_id: str) -> str:
        self.sessions._ensure(session_id)
        return self.docker.get_logs(session_id)
