"""artifacts/schemas.py — Pydantic request/response models for the Artifacts domain."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


class ExportRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    artifact_name: str = Field(..., min_length=1, description="Logical name for the artifact")
    version: str = Field(..., min_length=1, description="Semantic version tag (e.g. '1.0.0')")


# ---------------------------------------------------------------------------
# Response data payloads
# ---------------------------------------------------------------------------


class ArtifactMetaData(BaseModel):
    session_id: str
    name: str
    version: str
    bucket_name: Optional[str] = None
    object_key: Optional[str] = None
    size_bytes: Optional[int] = None
    created_at: Optional[datetime] = None


class ArtifactListData(BaseModel):
    artifacts: list[ArtifactMetaData]


class DownloadUrlData(BaseModel):
    url: str
    expires_in: int = Field(3600, description="URL validity in seconds")
