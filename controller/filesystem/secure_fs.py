"""
filesystem/secure_fs.py — Sandboxed filesystem operations.

All paths are resolved relative to workspace_root. Any path that escapes
the root (e.g. via .. traversal or symlink) raises FilesystemSecurityError.
"""
from __future__ import annotations

from pathlib import Path

from infrastructure.logging import get_logger
from infrastructure.sharding import get_workspace_path


class FilesystemSecurityError(Exception):
    """Raised when a path would escape the workspace root."""


class SecureFilesystem:
    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root.resolve()
        self.logger = get_logger(self.__class__.__name__)

    def _get_session_root(self, session_path: str) -> Path:
        """
        Extract session_id from the given path and compute sharded workspace root.

        The path argument comes from FilesystemService and is of the form:
        "{session_id}/{relative_path}"

        Returns the full sharded path: {workspace_root}/{shard_id}/{session_id}/
        """
        parts = session_path.split("/", 1)
        if not parts or not parts[0]:
            raise ValueError(f"Invalid session path: {session_path}")

        session_id = parts[0]
        sharded_path = get_workspace_path(session_id, str(self.workspace_root))
        return Path(sharded_path).resolve()

    def _resolve(self, session_path: str) -> Path:
        """
        Resolve a path inside a sharded session workspace.

        session_path format: "{session_id}/{relative_path}"

        Returns: {workspace_root}/{shard_id}/{session_id}/{relative_path}

        Validates that the resolved path doesn't escape the session root.
        """
        if Path(session_path).is_absolute():
            raise FilesystemSecurityError(
                f"Absolute paths are not allowed: {session_path!r}"
            )

        parts = session_path.split("/", 1)
        session_id = parts[0]
        relative_path = parts[1] if len(parts) > 1 else ""

        session_root = self._get_session_root(session_path)

        if not relative_path:
            return session_root

        candidate = (session_root / relative_path).resolve()

        try:
            candidate.relative_to(session_root)
        except ValueError:
            raise FilesystemSecurityError(
                f"Path {relative_path!r} escapes the session workspace"
            )

        # Extra guard: follow symlinks and re-check
        if candidate.is_symlink():
            real = candidate.resolve()
            try:
                real.relative_to(session_root)
            except ValueError:
                raise FilesystemSecurityError(
                    f"Symlink {relative_path!r} escapes the session workspace"
                )

        return candidate

    def read_file(self, path: str) -> str:
        resolved = self._resolve(path)
        if not resolved.exists():
            raise FileNotFoundError(f"File not found: {path!r}")
        return resolved.read_text(encoding="utf-8")

    def write_file(self, path: str, content: str) -> None:
        resolved = self._resolve(path)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        resolved.write_text(content, encoding="utf-8")

    def delete_file(self, path: str) -> None:
        resolved = self._resolve(path)
        if not resolved.exists():
            raise FileNotFoundError(f"File not found: {path!r}")
        resolved.unlink()
