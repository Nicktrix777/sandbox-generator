"""
filesystem/secure_fs.py — Sandboxed filesystem operations.

All paths are resolved relative to workspace_root. Any path that escapes
the root (e.g. via .. traversal or symlink) raises FilesystemSecurityError.
"""
from __future__ import annotations

from pathlib import Path

from infrastructure.logging import get_logger


class FilesystemSecurityError(Exception):
    """Raised when a path would escape the workspace root."""


class SecureFilesystem:
    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root.resolve()
        self.logger = get_logger(self.__class__.__name__)

    def _resolve(self, relative_path: str) -> Path:
        """
        Resolve a relative path inside the workspace root.

        Raises FilesystemSecurityError if the resolved path escapes the root.
        """
        if Path(relative_path).is_absolute():
            raise FilesystemSecurityError(
                f"Absolute paths are not allowed: {relative_path!r}"
            )

        candidate = (self.workspace_root / relative_path).resolve()

        try:
            candidate.relative_to(self.workspace_root)
        except ValueError:
            raise FilesystemSecurityError(
                f"Path {relative_path!r} escapes the workspace root"
            )

        # Extra guard: follow symlinks and re-check
        if candidate.is_symlink():
            real = candidate.resolve()
            try:
                real.relative_to(self.workspace_root)
            except ValueError:
                raise FilesystemSecurityError(
                    f"Symlink {relative_path!r} escapes the workspace root"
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
