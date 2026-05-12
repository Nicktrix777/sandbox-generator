"""filesystem/schemas.py — Pydantic request/response models for the Filesystem domain."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


class WriteFileRequest(BaseModel):
    path: str = Field(..., min_length=1, description="Relative path within the session workspace")
    content: str = Field(..., description="UTF-8 file content to write")


class PatchRequest(BaseModel):
    file_path: str = Field(..., min_length=1, description="Relative path of the file to patch")
    diff: str = Field(..., description="Unified diff to apply")


# ---------------------------------------------------------------------------
# Response data payloads
# ---------------------------------------------------------------------------


class FileListData(BaseModel):
    path: str
    files: list[str]


class FileContentData(BaseModel):
    path: str
    content: str


class PatchResultData(BaseModel):
    applied: bool
    hunks_applied: Optional[int] = None
    diff: Optional[str] = None
