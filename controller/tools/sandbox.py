import docker
import os
import uuid
import subprocess


class Sandbox:

    def __init__(self, workspace_path=None):

        self.workspace_path = workspace_path or os.getenv("WORKSPACE_PATH", "/workspace")
        self.host_workspace_path = os.getenv("HOST_WORKSPACE_PATH", "/workspace")

        self.use_docker = workspace_path is None

        if self.use_docker:
            self.client = docker.from_env()

        import sys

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

    def execute(self, workspace_id, language, command):

        runtime = self.runtimes[language]

        workspace_dir = os.path.join(self.workspace_path, workspace_id)
        os.makedirs(workspace_dir, exist_ok=True)

        if self.use_docker:
            # Execute the command directly in the container without writing to file
            if language == "python":
                docker_command = ["python", "-c", command]
            elif language == "bash":
                docker_command = ["bash", "-c", command]
            else:
                raise ValueError(f"Unsupported language: {language}")

            result = self.client.containers.run(
                runtime["image"],
                command=docker_command,
                working_dir=f"/workspace/{workspace_id}",
                volumes={
                    self.host_workspace_path: {
                        "bind": "/workspace",
                        "mode": "rw"
                    }
                },
                remove=True,
                stdout=True,
                stderr=True,
                network_disabled=True
            )

            output = result.decode()

        else:
            import sys
            # Execute the command directly in the subprocess without writing to file
            if language == "python":
                process = subprocess.run(
                    [sys.executable, "-c", command],
                    cwd=workspace_dir,
                    capture_output=True,
                    text=True
                )
            elif language == "bash":
                process = subprocess.run(
                    ["bash", "-c", command],
                    cwd=workspace_dir,
                    capture_output=True,
                    text=True
                )
            else:
                raise ValueError(f"Unsupported language: {language}")

            output = process.stdout + process.stderr

        return {
            "workspace_id": workspace_id,
            "output": output
        }

    def create_workspace(self):

        wid = str(uuid.uuid4())
        os.makedirs(os.path.join(self.workspace_path, wid), exist_ok=True)
        return wid