"""
worker.py - Background Worker for async sandbox jobs.
Consumes Redis Stream "sandbox_execution_jobs".
"""
import os
import time
import json
import traceback
import subprocess
import shlex
import re
import uuid
from pathlib import Path
from typing import Dict, Any, Callable, Optional

from execution.sandbox import Sandbox
from infrastructure.logging import get_logger
from infrastructure.redis_bus import RedisBus
from infrastructure.credential_manager import CredentialManager
from execution.docker_manager import DockerSessionManager
from sessions.registry import SessionRegistry
from metrics.repository import PostgresMetricsRepository
from artifacts.service import ArtifactService
from sessions.service import SessionService
from infrastructure.db import init_db

logger = get_logger("worker")

class ActionHandlerRegistry:
    def __init__(self):
        self._handlers: Dict[str, Callable] = {}

    def register(self, action: str, handler: Callable):
        self._handlers[action] = handler

    def handle(self, action: str, session_id: str, payload: dict, context: dict, job_id: str) -> str:
        handler = self._handlers.get(action)
        if not handler:
            raise ValueError(f"Unknown action: {action}")
        return handler(session_id, payload, context, job_id)

def handle_run_bash(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    sandbox: Sandbox = context["sandbox"]
    command = payload.get("command")
    result = sandbox.execute(workspace_id=session_id, language="bash", command=command)
    return result.get("output", "")

def handle_build_image(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    docker: DockerSessionManager = context["docker"]
    logs = []
    for line in docker.build_image_with_logs(session_id):
        logs.append(line.strip())
    output = "\n".join(logs)
    try:
        docker.restart_session(session_id)
    except Exception as restart_err:
        logger.warning(f"Failed to restart session {session_id} after build: {restart_err}")
    return output

def handle_export_artifact(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    artifact_svc: ArtifactService = context["artifact_svc"]
    artifact_name = payload.get("artifact_name")
    version = payload.get("version")
    
    metadata = artifact_svc.export_artifact_sync(
        session_id=session_id,
        artifact_name=artifact_name,
        version=version
    )
    return json.dumps(metadata)

def handle_run_exec(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    docker = context["docker"]
    redis_bus = context["redis_bus"]
    
    command = payload.get("command")
    workdir = payload.get("workdir", ".")
    
    logs = []
    for chunk in docker.exec_run_stream(session_id, command, workdir):
        redis_bus.append_output_chunk(job_id, chunk)
        logs.append(chunk)
    
    return "".join(logs)

def _git_env_for_session(session_id: str, redis_bus) -> Dict[str, str]:
    cred_mgr = CredentialManager(redis_bus.client)
    creds = cred_mgr.get_credentials(session_id)
    git_token = creds.get("git_token")
    env = {}
    if git_token:
        env["GIT_CREDENTIALS"] = f"https://token:{git_token}@github.com"
    return env


def handle_git_clone(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    sandbox = context["sandbox"]
    redis_bus = context["redis_bus"]
    repo_url = payload.get("repo_url")
    branch = payload.get("branch", "main")

    if not re.match(r'^https?://[a-zA-Z0-9._\-/@:]+\.git$', repo_url):
        raise ValueError(f"Invalid repo URL: {repo_url!r}")
    if not re.match(r'^[a-zA-Z0-9._/\-]+$', branch):
        raise ValueError(f"Invalid branch name: {branch!r}")

    env = _git_env_for_session(session_id, redis_bus)
    if not env:
        raise ValueError(f"No git token configured for session {session_id}")

    command = f"git clone -b {shlex.quote(branch)} {shlex.quote(repo_url)} ."
    result = sandbox.execute(workspace_id=session_id, language="bash", command=command, env=env)
    if result.get("exit_code", 0) != 0:
        raise ValueError(f"Git clone failed: {result.get('output', '')}")
    return result.get("output", "")

def handle_git_status(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    sandbox = context["sandbox"]
    result = sandbox.execute(workspace_id=session_id, language="bash", command="git status")
    return result.get("output", "")

def handle_git_commit(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    sandbox = context["sandbox"]
    redis_bus = context["redis_bus"]
    message = payload.get("message", "Update")
    paths = payload.get("paths", ["."])
    paths_str = " ".join(shlex.quote(p) for p in paths)
    env = _git_env_for_session(session_id, redis_bus)
    command = f"git add {paths_str} && git commit -m {shlex.quote(message)}"
    result = sandbox.execute(workspace_id=session_id, language="bash", command=command, env=env)
    if result.get("exit_code", 0) != 0:
        raise ValueError(f"Git commit failed: {result.get('output', '')}")
    return result.get("output", "")

def handle_git_push(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    sandbox = context["sandbox"]
    redis_bus = context["redis_bus"]
    remote = payload.get("remote", "origin")
    branch = payload.get("branch", "main")

    if not re.match(r'^[a-zA-Z0-9._/\-]+$', branch):
        raise ValueError(f"Invalid branch name: {branch!r}")
    if not re.match(r'^[a-zA-Z0-9._\-]+$', remote):
        raise ValueError(f"Invalid remote name: {remote!r}")

    env = _git_env_for_session(session_id, redis_bus)
    if not env:
        raise ValueError(f"No git token configured for session {session_id}")

    command = f"git push {shlex.quote(remote)} {shlex.quote(branch)}"
    result = sandbox.execute(workspace_id=session_id, language="bash", command=command, env=env)
    if result.get("exit_code", 0) != 0:
        raise ValueError(f"Git push failed: {result.get('output', '')}")
    return result.get("output", "")

def handle_git_branch(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    sandbox = context["sandbox"]
    action = payload.get("action", "list")
    branch = payload.get("branch", "")
    
    if branch and not re.match(r'^[a-zA-Z0-9._/\-]+$', branch):
        raise ValueError(f"Invalid branch name: {branch!r}")
    
    if action == "create":
        command = f"git branch {shlex.quote(branch)}"
    elif action == "delete":
        command = f"git branch -D {shlex.quote(branch)}"
    else:
        command = "git branch"
        
    result = sandbox.execute(workspace_id=session_id, language="bash", command=command)
    if result.get("exit_code", 0) != 0:
        raise ValueError(f"Git branch failed: {result.get('output', '')}")
    return result.get("output", "")

def handle_git_checkout(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    sandbox = context["sandbox"]
    branch = payload.get("branch")
    create = payload.get("create", False)
    
    if not re.match(r'^[a-zA-Z0-9._/\-]+$', branch):
        raise ValueError(f"Invalid branch name: {branch!r}")
        
    cmd = "git checkout -b" if create else "git checkout"
    command = f"{cmd} {shlex.quote(branch)}"
    result = sandbox.execute(workspace_id=session_id, language="bash", command=command)
    if result.get("exit_code", 0) != 0:
        raise ValueError(f"Git checkout failed: {result.get('output', '')}")
    return result.get("output", "")

def handle_git_merge(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    sandbox = context["sandbox"]
    branch = payload.get("branch")
    
    if not re.match(r'^[a-zA-Z0-9._/\-]+$', branch):
        raise ValueError(f"Invalid branch name: {branch!r}")
        
    command = f"git merge {shlex.quote(branch)}"
    result = sandbox.execute(workspace_id=session_id, language="bash", command=command)
    if result.get("exit_code", 0) != 0:
        raise ValueError(f"Git merge failed: {result.get('output', '')}")
    return result.get("output", "")

def handle_git_add(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    sandbox = context["sandbox"]
    paths = payload.get("paths", ["."])
    paths_str = " ".join(shlex.quote(p) for p in paths)
    command = f"git add {paths_str}"
    result = sandbox.execute(workspace_id=session_id, language="bash", command=command)
    if result.get("exit_code", 0) != 0:
        raise ValueError(f"Git add failed: {result.get('output', '')}")
    return result.get("output", "")

def handle_git_remote(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    sandbox = context["sandbox"]
    action = payload.get("action", "add")
    name = payload.get("name", "origin")
    url = payload.get("url")
    
    if not re.match(r'^[a-zA-Z0-9._\-]+$', name):
        raise ValueError(f"Invalid remote name: {name!r}")
    if action == "add" and not re.match(r'^https?://[a-zA-Z0-9._\-/@:]+\.git$', url):
        raise ValueError(f"Invalid repo URL: {url!r}")
        
    parts = ["git", "remote", shlex.quote(action), shlex.quote(name)]
    if url:
        parts.append(shlex.quote(url))
    command = " ".join(parts)
    result = sandbox.execute(workspace_id=session_id, language="bash", command=command)
    if result.get("exit_code", 0) != 0:
        raise ValueError(f"Git remote failed: {result.get('output', '')}")
    return result.get("output", "")

def handle_git_pull(session_id: str, payload: dict, context: dict, job_id: str) -> str:
    sandbox = context["sandbox"]
    redis_bus = context["redis_bus"]
    remote = payload.get("remote", "origin")
    branch = payload.get("branch", "main")

    if not re.match(r'^[a-zA-Z0-9._/\-]+$', branch):
        raise ValueError(f"Invalid branch name: {branch!r}")
    if not re.match(r'^[a-zA-Z0-9._\-]+$', remote):
        raise ValueError(f"Invalid remote name: {remote!r}")

    env = _git_env_for_session(session_id, redis_bus)
    if not env:
        raise ValueError(f"No git token configured for session {session_id}")

    command = f"git pull {shlex.quote(remote)} {shlex.quote(branch)}"
    result = sandbox.execute(workspace_id=session_id, language="bash", command=command, env=env)
    if result.get("exit_code", 0) != 0:
        raise ValueError(f"Git pull failed: {result.get('output', '')}")
    return result.get("output", "")

def build_registry() -> ActionHandlerRegistry:
    registry = ActionHandlerRegistry()
    registry.register("run_bash", handle_run_bash)
    registry.register("build_image", handle_build_image)
    registry.register("export_artifact", handle_export_artifact)
    registry.register("git_clone", handle_git_clone)
    registry.register("git_status", handle_git_status)
    registry.register("git_commit", handle_git_commit)
    registry.register("git_push", handle_git_push)
    registry.register("git_branch", handle_git_branch)
    registry.register("git_checkout", handle_git_checkout)
    registry.register("git_merge", handle_git_merge)
    registry.register("git_add", handle_git_add)
    registry.register("git_remote", handle_git_remote)
    registry.register("git_pull", handle_git_pull)
    registry.register("run_exec", handle_run_exec)
    return registry

def main():
    logger.info("sandbox_worker_starting", extra={"event": "worker_startup"})
    init_db()
    redis_bus = RedisBus()
    
    stream_name = "sandbox_execution_jobs"
    group_name = "worker_group"
    
    redis_bus.ensure_consumer_group(stream_name, group_name)
    
    workspace_root = Path(os.environ.get("WORKSPACE_PATH", "/workspace"))
    sandbox = Sandbox(workspace_path=workspace_root)
    docker = DockerSessionManager(workspace_root)
    
    session_registry = SessionRegistry(redis_bus.client)
    docker.registry = session_registry
    
    session_svc = SessionService(registry=session_registry, docker=docker, metrics=None, redis_bus=redis_bus)
    metrics = PostgresMetricsRepository()
    
    audit_root = Path(os.environ.get("AUDIT_PATH", "/audit"))
    artifact_svc = ArtifactService(
        artifact_path=audit_root / "artifacts",
        docker=docker,
        session_service=session_svc,
        redis_bus=redis_bus,
    )
    
    action_registry = build_registry()
    context = {
        "sandbox": sandbox,
        "docker": docker,
        "redis_bus": redis_bus,
        "artifact_svc": artifact_svc,
        "workspace_root": workspace_root
    }
    
    worker_id = f"worker_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    logger.info("worker_ready_for_jobs", extra={"worker_id": worker_id})
    
    while True:
        try:
            # Block for up to 5 seconds waiting for new jobs
            messages = redis_bus.client.xreadgroup(
                group_name,
                worker_id,
                {stream_name: ">"},
                count=1,
                block=5000
            )
            
            if not messages:
                continue
                
            for stream, msg_list in messages:
                for msg_id, msg_data in msg_list:
                    job_id = msg_data.get("job_id")
                    action = msg_data.get("action")
                    
                    session_id = None
                    
                    logger.info("job_received", extra={"job_id": job_id, "action": action})
                    redis_bus.update_job(job_id, status="running")
                    
                    duration_ms = 0
                    try:
                        job = redis_bus.get_job(job_id)
                        if not job:
                            raise ValueError(f"Job state not found in Redis for job_id: {job_id}")
                            
                        session_id = job.get("session_id")
                        payload = json.loads(job.get("payload", "{}"))
                        
                        redis_bus.emit_event("sandbox.job.started", {
                            "job_id": job_id,
                            "session_id": session_id,
                            "action": action
                        })
                        
                        start_time = time.monotonic()
                        output = action_registry.handle(action, session_id, payload, context, job_id)
                        duration_ms = round((time.monotonic() - start_time) * 1000)
                            
                        redis_bus.update_job(job_id, status="completed", output=output)
                        metrics.record_execution({
                            "job_id": job_id,
                            "session_id": session_id,
                            "action": action,
                            "exit_code": 0,
                            "duration_ms": duration_ms,
                            "status": "completed"
                        })
                        redis_bus.emit_event("sandbox.job.completed", {
                            "job_id": job_id,
                            "session_id": session_id,
                            "action": action,
                            "exit_code": 0
                        })
                        logger.info("job_completed", extra={"job_id": job_id})
                        
                        # Acknowledge the message so it doesn't get redelivered
                        redis_bus.client.xack(stream_name, group_name, msg_id)
                        
                    except Exception as e:
                        logger.error("action_failed", extra={"job_id": job_id, "error": str(e)})
                        
                        attempt_count = redis_bus.increment_attempt_count(job_id)
                        if attempt_count >= 3:
                            # Dead letter queue
                            redis_bus.client.xadd("sandbox_execution_dlq", {"job_id": job_id, "action": action, "error": str(e)})
                            redis_bus.update_job(job_id, status="dead", output=str(e))
                            redis_bus.client.xack(stream_name, group_name, msg_id)
                        else:
                            # Don't acknowledge, let it retry
                            redis_bus.update_job(job_id, status="failed", output=str(e))
                        
                        metrics.record_execution({
                            "job_id": job_id,
                            "session_id": session_id,
                            "action": action,
                            "exit_code": 1,
                            "duration_ms": duration_ms if 'duration_ms' in locals() else 0,
                            "status": "failed",
                            "error_message": str(e)
                        })
                        redis_bus.emit_event("sandbox.job.failed", {
                            "job_id": job_id,
                            "session_id": session_id,
                            "action": action,
                            "error_message": str(e)
                        })
                        
        except Exception as e:
            logger.error("worker_loop_error", extra={"error": str(e)})
            time.sleep(1)

if __name__ == "__main__":
    main()
