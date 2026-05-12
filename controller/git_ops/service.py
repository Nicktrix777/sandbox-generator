"""
git/service.py — Git operations service.

Owns: git_clone, git_status, git_commit, git_push, git_branch, git_checkout,
      git_merge, git_add, git_remote, git_pull
Depends on: SessionService, RedisBus
"""
from __future__ import annotations

from infrastructure.logging import get_logger, mask_url_credentials


class GitService:
    def __init__(self, session_service, redis_bus):
        self.sessions = session_service
        self.redis_bus = redis_bus
        self.logger = get_logger(self.__class__.__name__)

    def _publish_job(self, session_id: str, action: str, payload: dict) -> str:
        self.sessions._ensure(session_id)
        job_id = self.redis_bus.publish_job(
            queue_name="sandbox_execution_jobs",
            session_id=session_id,
            action=action,
            payload=payload,
        )
        return job_id

    def _log_dispatched(self, session_id: str, op_action: str, job_id: str, **extra) -> None:
        self.logger.info(
            "git_op_dispatched",
            extra={
                "event": "git_op_dispatched",
                "session_id": session_id,
                "action": op_action,
                "job_id": job_id,
                **extra,
            },
        )

    def clone(self, session_id: str, repo_url: str, branch: str = "main") -> str:
        job_id = self._publish_job(session_id, "git_clone", {"repo_url": repo_url, "branch": branch})
        self._log_dispatched(
            session_id, "git_clone", job_id,
            repo_url=mask_url_credentials(repo_url),  # credentials stripped
            branch=branch,
        )
        return job_id

    def status(self, session_id: str) -> str:
        job_id = self._publish_job(session_id, "git_status", {})
        self._log_dispatched(session_id, "git_status", job_id)
        return job_id

    def commit(self, session_id: str, message: str, paths: list[str] = None) -> str:
        payload = {"message": message, "paths": paths or ["."]}
        job_id = self._publish_job(session_id, "git_commit", payload)
        self._log_dispatched(session_id, "git_commit", job_id, path_count=len(payload["paths"]))
        return job_id

    def push(self, session_id: str, remote: str = "origin", branch: str = "main") -> str:
        job_id = self._publish_job(session_id, "git_push", {"remote": remote, "branch": branch})
        self._log_dispatched(session_id, "git_push", job_id, remote=remote, branch=branch)
        return job_id

    def branch(self, session_id: str, action: str, branch_name: str = "") -> str:
        job_id = self._publish_job(session_id, "git_branch", {"action": action, "branch": branch_name})
        self._log_dispatched(session_id, "git_branch", job_id, branch_action=action, branch=branch_name)
        return job_id

    def checkout(self, session_id: str, branch_name: str, create: bool = False) -> str:
        job_id = self._publish_job(session_id, "git_checkout", {"branch": branch_name, "create": create})
        self._log_dispatched(session_id, "git_checkout", job_id, branch=branch_name, create=create)
        return job_id

    def merge(self, session_id: str, branch_name: str) -> str:
        job_id = self._publish_job(session_id, "git_merge", {"branch": branch_name})
        self._log_dispatched(session_id, "git_merge", job_id, branch=branch_name)
        return job_id

    def add(self, session_id: str, paths: list[str]) -> str:
        job_id = self._publish_job(session_id, "git_add", {"paths": paths})
        self._log_dispatched(session_id, "git_add", job_id, path_count=len(paths))
        return job_id

    def remote(self, session_id: str, action: str, name: str, url: str) -> str:
        job_id = self._publish_job(session_id, "git_remote", {"action": action, "name": name, "url": url})
        self._log_dispatched(
            session_id, "git_remote", job_id,
            remote_action=action, remote_name=name,
            url=mask_url_credentials(url),  # credentials stripped
        )
        return job_id

    def pull(self, session_id: str, remote: str = "origin", branch: str = "main") -> str:
        job_id = self._publish_job(session_id, "git_pull", {"remote": remote, "branch": branch})
        self._log_dispatched(session_id, "git_pull", job_id, remote=remote, branch=branch)
        return job_id
