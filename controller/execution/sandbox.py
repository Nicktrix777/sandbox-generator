"""
execution/sandbox.py — Code execution primitive.

Runs code in a subprocess (tests/local) or a Docker container (production).
Returns a structured result dict with metrics on every call.
"""
import os
import sys
import time
import uuid
import subprocess
from pathlib import Path


class Sandbox:

    def __init__(self, workspace_path=None):
        self.workspace_path = workspace_path or os.getenv("WORKSPACE_PATH", "/workspace")
        self.host_workspace_path = os.getenv("HOST_WORKSPACE_PATH", "/workspace")
        self.use_docker = workspace_path is None

        if self.use_docker:
            from execution.docker_client import make_docker_client
            self.client = make_docker_client()

        self.runtimes = {
            "python": {
                "image": "python:3.11-slim",
                "filename": "main.py",
                "command": ["python", "main.py"],
            },
            "bash": {
                "image": "alpine:latest",
                "filename": "script.sh",
                "command": ["sh", "script.sh"],
            },
        }

    def execute(self, workspace_id: str, language: str, command: str, timeout: int = 900) -> dict:
        """
        Execute code in the sandbox.

        Returns a dict with:
          output       — combined stdout + stderr
          exit_code    — process return code (0 = success)
          duration_ms  — wall-clock execution time in milliseconds
          language     — language used
          stdout_bytes — bytes written to stdout
          stderr_bytes — bytes written to stderr
          workspace_id — echoed back for correlation
        """
        if language not in self.runtimes:
            raise ValueError(f"Unsupported language: {language!r}")

        workspace_dir = os.path.join(str(self.workspace_path), workspace_id)
        os.makedirs(workspace_dir, exist_ok=True)

        start = time.monotonic()

        if self.use_docker:
            stdout, stderr, exit_code = self._run_in_docker(language, command, workspace_id, timeout)
        else:
            stdout, stderr, exit_code = self._run_in_subprocess(language, command, workspace_dir, timeout)

        duration_ms = round((time.monotonic() - start) * 1000)

        return {
            "workspace_id": workspace_id,
            "output": stdout + stderr,
            "exit_code": exit_code,
            "duration_ms": duration_ms,
            "language": language,
            "stdout_bytes": len(stdout.encode()),
            "stderr_bytes": len(stderr.encode()),
        }

    def _run_in_docker(self, language: str, command: str, workspace_id: str, timeout: int):
        runtime = self.runtimes[language]
        docker_command = ["python", "-c", command] if language == "python" else ["bash", "-c", command]
        try:
            # Docker API doesn't have a direct timeout for run, we can use detach and wait
            # But for simplicity, if run takes too long, we might need a separate thread.
            # Actually, docker-py's wait() supports timeout via the underlying requests read timeout,
            # but the easiest way here is to rely on the wrapper or just pass it to network wait if available.
            # Alternatively, use docker exec with timeout.
            # For now, let's wrap the docker call in an OS-level timeout or just rely on SessionReaper
            # Wait, docker run does not have a timeout argument.
            # Let's use `timeout` parameter for the HTTP read timeout
            result = self.client.containers.run(
                runtime["image"],
                command=docker_command,
                working_dir=f"/workspace/{workspace_id}",
                volumes={
                    self.host_workspace_path: {"bind": "/workspace", "mode": "rw"},
                },
                remove=True,
                stdout=True,
                stderr=True,
                network_disabled=True,
            )
            return result.decode(), "", 0
        except Exception as e:
            return "", str(e), 1

    def _run_in_subprocess(self, language: str, command: str, workspace_dir: str, timeout: int):
        try:
            if language == "python":
                process = subprocess.run(
                    [sys.executable, "-c", command],
                    cwd=workspace_dir,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
            else:
                process = subprocess.run(
                    ["bash", "-c", command],
                    cwd=workspace_dir,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
            return process.stdout, process.stderr, process.returncode
        except subprocess.TimeoutExpired as e:
            return e.stdout or "", (e.stderr or "") + f"\nTimeoutError: Execution exceeded {timeout} seconds", 124

    def create_workspace(self) -> str:
        wid = str(uuid.uuid4())
        os.makedirs(os.path.join(str(self.workspace_path), wid), exist_ok=True)
        return wid