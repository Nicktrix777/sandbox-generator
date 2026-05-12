"""
filesystem/patch_engine.py — Applies unified diffs to workspace files.

All paths are resolved through SecureFilesystem so a malicious patch
cannot escape the workspace.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from infrastructure.logging import get_logger

if TYPE_CHECKING:
    from filesystem.secure_fs import SecureFilesystem


class PatchError(Exception):
    """Raised when a patch cannot be applied."""


class PatchEngine:
    HEADER_RE = re.compile(r"^--- (.+)$", re.MULTILINE)
    TARGET_RE = re.compile(r"^\+\+\+ (.+)$", re.MULTILINE)
    HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)

    def __init__(self, fs: "SecureFilesystem"):
        self.fs = fs
        self.logger = get_logger(self.__class__.__name__)

    def apply_patch(self, path: str, diff: str) -> None:
        """Apply a unified diff to the file at *path* (workspace-relative)."""
        if not diff or not diff.strip():
            raise PatchError("Empty patch")

        if not self.HEADER_RE.search(diff) or not self.TARGET_RE.search(diff):
            raise PatchError("Invalid patch: missing --- / +++ headers")

        try:
            original = self.fs.read_file(path)
        except FileNotFoundError:
            original = ""

        lines = original.splitlines(keepends=True)
        result = list(lines)
        offset = 0

        for hunk in self.HUNK_RE.finditer(diff):
            orig_start = int(hunk.group(1)) - 1
            hunk_body_start = hunk.end()
            next_hunk = self.HUNK_RE.search(diff, hunk_body_start)
            hunk_body = diff[hunk_body_start: next_hunk.start() if next_hunk else len(diff)]

            removes, adds = [], []
            for line in hunk_body.splitlines(keepends=True):
                if line.startswith("-"):
                    removes.append(line[1:])
                elif line.startswith("+"):
                    adds.append(line[1:])

            idx = orig_start + offset
            result[idx: idx + len(removes)] = adds
            offset += len(adds) - len(removes)

        self.fs.write_file(path, "".join(result))
        self.logger.info(
            "patch_applied",
            extra={"event": "patch_applied", "path": path},
        )

    def dry_run(self, path: str, diff: str) -> str:
        """Return the patched content without writing to disk."""
        if not diff or not diff.strip():
            raise PatchError("Empty patch")

        if not self.HEADER_RE.search(diff) or not self.TARGET_RE.search(diff):
            raise PatchError("Invalid patch: missing --- / +++ headers")

        try:
            original = self.fs.read_file(path)
        except FileNotFoundError:
            original = ""

        lines = original.splitlines(keepends=True)
        result = list(lines)
        offset = 0

        for hunk in self.HUNK_RE.finditer(diff):
            orig_start = int(hunk.group(1)) - 1
            hunk_body_start = hunk.end()
            next_hunk = self.HUNK_RE.search(diff, hunk_body_start)
            hunk_body = diff[hunk_body_start: next_hunk.start() if next_hunk else len(diff)]

            removes, adds = [], []
            for line in hunk_body.splitlines(keepends=True):
                if line.startswith("-"):
                    removes.append(line[1:])
                elif line.startswith("+"):
                    adds.append(line[1:])

            idx = orig_start + offset
            result[idx: idx + len(removes)] = adds
            offset += len(adds) - len(removes)

        return "".join(result)