"""
filesystem/service.py — File read/write/list/patch logic.

Owns: read_file, write_file, delete_file, list_files, apply_patch.
Depends on: SecureFilesystem, PatchEngine, SessionService.
"""
from __future__ import annotations

from pathlib import Path

from infrastructure.logging import get_logger
from infrastructure.sharding import get_workspace_path
from filesystem.secure_fs import SecureFilesystem, FilesystemSecurityError
from filesystem.patch_engine import PatchEngine


class FilesystemService:
    def __init__(
        self,
        fs: SecureFilesystem,
        patch_engine: PatchEngine,
        session_service,     # SessionService
    ):
        self.fs = fs
        self.patch_engine = patch_engine
        self.sessions = session_service
        self.logger = get_logger(self.__class__.__name__)

    def read_file(self, session_id: str, path: str) -> str:
        self.sessions._ensure(session_id)
        content = self.fs.read_file(str(Path(session_id) / path))
        self.logger.debug(
            "fs_file_read",
            extra={"event": "fs_file_read", "session_id": session_id, "path": path},
        )
        return content

    def write_file(self, session_id: str, path: str, content: str) -> None:
        self.sessions._ensure(session_id)
        self.fs.write_file(str(Path(session_id) / path), content)
        self.logger.info(
            "fs_file_written",
            extra={
                "event": "fs_file_written",
                "session_id": session_id,
                "path": path,
                "content_bytes": len(content.encode()),  # size only — never the content itself
            },
        )

    def delete_file(self, session_id: str, path: str) -> None:
        self.sessions._ensure(session_id)
        self.fs.delete_file(str(Path(session_id) / path))
        self.logger.info(
            "fs_file_deleted",
            extra={"event": "fs_file_deleted", "session_id": session_id, "path": path},
        )

    def list_files(self, session_id: str, path: str = "") -> list[str]:
        self.sessions._ensure(session_id)
        session_root = Path(get_workspace_path(session_id, str(self.fs.workspace_root)))
        base = (session_root / path).resolve()
        try:
            base.relative_to(session_root)
        except Exception:
            self.logger.warning(
                "fs_security_violation",
                extra={
                    "event": "fs_security_violation",
                    "session_id": session_id,
                    "path": path,
                    "reason": "path escapes session workspace",
                },
            )
            raise FilesystemSecurityError(f"path escapes session workspace: {path}")
        if not base.exists():
            raise FileNotFoundError(f"{base} does not exist")
        if not base.is_dir():
            raise NotADirectoryError(f"{base} is not a directory")
        return [p.name for p in base.iterdir()]

    def apply_patch(self, session_id: str, file_path: str, diff: str) -> None:
        self.sessions._ensure(session_id)
        self.patch_engine.apply_patch(str(Path(session_id) / file_path), diff)
        self.logger.info(
            "fs_patch_applied",
            extra={
                "event": "fs_patch_applied",
                "session_id": session_id,
                "file_path": file_path,
                # diff content is never logged — may contain secrets or PII
            },
        )

    def dry_run_patch(self, session_id: str, file_path: str, diff: str) -> str:
        self.sessions._ensure(session_id)
        result = self.patch_engine.dry_run(str(Path(session_id) / file_path), diff)
        self.logger.debug(
            "fs_patch_dry_run",
            extra={
                "event": "fs_patch_dry_run",
                "session_id": session_id,
                "file_path": file_path,
            },
        )
        return result
