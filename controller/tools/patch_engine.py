from __future__ import annotations

import re
from typing import List

from core.filesystem import SecureFilesystem
from core.logger import get_logger


class PatchValidationError(Exception):
    """Raised when a patch is malformed or unsafe."""


class PatchEngine:
    """
    Applies unified diff patches to files inside the workspace using SecureFilesystem.
    Only single-file patches are supported in Phase 0.
    """

    def __init__(self, filesystem: SecureFilesystem | None = None) -> None:
        self.fs = filesystem or SecureFilesystem()
        self.logger = get_logger(self.__class__.__name__)

    # -----------------------------------------------------------
    # public API
    # -----------------------------------------------------------

    def apply_patch(self, file_path: str, diff: str) -> None:
        """Apply a unified diff patch to a workspace file."""

        self.logger.info(
            "patch_apply_start",
            extra={
                "event": "patch_apply_start",
                "file_path": file_path,
                "patch_size": len(diff),
            },
        )

        try:
            self.validate_patch(diff)

            try:
                original = self.fs.read_file(file_path)
                file_exists = True
            except FileNotFoundError:
                original = ""
                file_exists = False

            patched = self._apply_unified_diff(original, diff)

            self.fs.write_file(file_path, patched)

            self.logger.info(
                "patch_apply_success",
                extra={
                    "event": "patch_apply_success",
                    "file_path": file_path,
                    "original_size": len(original),
                    "patched_size": len(patched),
                    "file_previously_exists": file_exists,
                },
            )

        except Exception as e:

            self.logger.error(
                "patch_apply_failed",
                extra={
                    "event": "patch_apply_failed",
                    "file_path": file_path,
                    "error": str(e),
                },
            )

            raise

    def dry_run(self, file_path: str, diff: str) -> str:
        """
        Apply patch without writing to disk.
        Returns the resulting file contents.
        """

        self.logger.info(
            "patch_dry_run",
            extra={
                "event": "patch_dry_run",
                "file_path": file_path,
                "patch_size": len(diff),
            },
        )

        self.validate_patch(diff)

        try:
            original = self.fs.read_file(file_path)
        except FileNotFoundError:
            original = ""

        return self._apply_unified_diff(original, diff)

    def validate_patch(self, diff: str) -> None:
        """Basic validation for unified diff structure."""

        if not diff.strip():

            self.logger.error(
                "patch_validation_failed",
                extra={
                    "event": "patch_validation_failed",
                    "reason": "patch_empty",
                },
            )

            raise PatchValidationError("patch is empty")

        if "---" not in diff or "+++" not in diff:

            self.logger.error(
                "patch_validation_failed",
                extra={
                    "event": "patch_validation_failed",
                    "reason": "missing_headers",
                },
            )

            raise PatchValidationError("patch missing file headers")

        if "@@" not in diff:

            self.logger.error(
                "patch_validation_failed",
                extra={
                    "event": "patch_validation_failed",
                    "reason": "missing_hunks",
                },
            )

            raise PatchValidationError("patch missing hunk markers")

    # -----------------------------------------------------------
    # diff processing
    # -----------------------------------------------------------

    def _apply_unified_diff(self, original: str, diff: str) -> str:
        """
        Minimal unified diff interpreter.
        Supports additions, deletions, and unchanged lines.
        """

        original_lines: List[str] = original.splitlines(keepends=True)
        diff_lines: List[str] = diff.splitlines(keepends=True)

        patched: List[str] = []
        original_index = 0

        hunk_pattern = re.compile(r"@@ -(\d+),?(\d*) \+(\d+),?(\d*) @@")

        i = 0
        while i < len(diff_lines):

            line = diff_lines[i]

            # Skip diff file headers
            if line.startswith("---") or line.startswith("+++"):
                i += 1
                continue

            if line.startswith("@@"):

                # Accept simplified hunks used in tests: "@@"
                if line.strip() == "@@":
                    i += 1
                    continue

                match = hunk_pattern.match(line)
                if not match:
                    raise PatchValidationError(f"invalid hunk header: {line}")

                start_line = int(match.group(1)) - 1

                while original_index < start_line:
                    patched.append(original_lines[original_index])
                    original_index += 1

                i += 1
                continue

            if line.startswith("+"):
                patched.append(line[1:])
                i += 1
                continue

            if line.startswith("-"):
                original_index += 1
                i += 1
                continue

            if line.startswith(" "):
                patched.append(line[1:])
                original_index += 1
                i += 1
                continue

            i += 1

        patched.extend(original_lines[original_index:])

        return "".join(patched)