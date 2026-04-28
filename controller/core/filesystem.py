from __future__ import annotations

import typing
from pathlib import Path

from .logger import get_logger


WORKSPACE_ROOT: Path = Path("/workspace").resolve()


class FilesystemSecurityError(Exception):
    """Raised when a filesystem operation violates the security policy."""


class SecureFilesystem:
    """Helper that restricts all filesystem access to a single workspace root.

    The controller is assumed to be running in a container where ``/app`` is
    immutable application code and ``/workspace`` is the only writable area.
    Anything that touches the filesystem is required to go through this class
    so that attacks involving absolute paths, symlinks, or traversal sequences
    are rejected.
    """

    def __init__(self, workspace_root: Path = WORKSPACE_ROOT) -> None:
        # store the canonical root so that callers can't override it with a
        # relative path or a different location later.
        self.workspace_root: Path = workspace_root.resolve()
        self.logger = get_logger(self.__class__.__name__)

    def _resolve_path(self, relative_path: typing.Union[str, Path]) -> Path:
        """Return an absolute path under ``workspace_root`` for the given input.

        The input must be a *relative* path.  Absolute paths are rejected
        immediately.  After joining with the workspace root we resolve the
        result, following any symlinks, and then verify that the final
        location is inside the workspace.  This prevents traversal attacks as
        well as symlink bypass attempts.
        """

        p = Path(relative_path)
        if p.is_absolute():
            raise FilesystemSecurityError(
                f"absolute paths are not permitted: {relative_path!r}"
            )

        # ``resolve(strict=False)`` is safe for paths that do not yet exist;
        # it will collapse ``..`` segments and follow any existing symbolic
        # links.  We then check that the resulting path is a subpath of the
        # workspace root.
        candidate = (self.workspace_root / p).resolve()
        try:
            candidate.relative_to(self.workspace_root)
        except Exception:  # noqa: BLE001 - explicit catch for clarity
            raise FilesystemSecurityError(
                f"path escapes workspace or traversal attempt: {relative_path!r}"
            )
        return candidate

    # ------------------------------------------------------------------
    # public operations
    # ------------------------------------------------------------------

    def write_file(self, relative_path: str, content: str) -> None:
        """Write ``content`` to a file inside the workspace.

        Parent directories are created automatically.  The data is written using
        UTF-8 encoding.  A structured audit log entry is emitted for every
        mutation.
        """

        dest = self._resolve_path(relative_path)
        dest.parent.mkdir(parents=True, exist_ok=True)

        encoded = content.encode("utf-8")
        with open(dest, "wb") as f:
            f.write(encoded)

        self.logger.info(
            "write",
            extra={
                "event": "file_written",
                "path": str(dest),
                "size": len(encoded),
            },
        )

    def read_file(self, relative_path: str) -> str:
        """Return the contents of the given workspace file as a string.

        If the file does not exist a :class:`FileNotFoundError` is raised.  The
        contents are decoded using UTF-8.
        """

        src = self._resolve_path(relative_path)
        if not src.exists():
            raise FileNotFoundError(f"{src} does not exist")

        with open(src, "rb") as f:
            data = f.read()
        return data.decode("utf-8")

    def delete_file(self, relative_path: str) -> None:
        """Remove a file from the workspace.

        A :class:`FileNotFoundError` is raised if the path does not exist.  An
        audit log entry is recorded on success.
        """

        target = self._resolve_path(relative_path)
        if not target.exists():
            raise FileNotFoundError(f"{target} does not exist")

        # ``unlink()`` will remove files or symlinks; directories are not
        # permitted by the controller's API.
        target.unlink()

        self.logger.info(
            "delete",
            extra={
                "event": "file_deleted",
                "path": str(target),
            },
        )
