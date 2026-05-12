"""artifacts/router.py — Artifact export and download HTTP endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import get_service
from artifacts.schemas import (
    ArtifactListData,
    ArtifactMetaData,
    DownloadUrlData,
    ExportRequest,
)
from common import ApiResponse
from sessions.service import SessionNotFoundError

router = APIRouter()


@router.post("/export", response_model=ApiResponse[ArtifactMetaData])
def export_artifact(req: ExportRequest):
    svc = get_service("artifact")
    try:
        metadata = svc.export_artifact(
            session_id=req.session_id,
            artifact_name=req.artifact_name,
            version=req.version,
        )
        data = ArtifactMetaData(**metadata) if isinstance(metadata, dict) else ArtifactMetaData.model_validate(metadata)
        return ApiResponse(status="success", data=data)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/", response_model=ApiResponse[ArtifactListData])
def list_artifacts():
    svc = get_service("artifact")
    raw = svc.list_artifacts()
    artifacts = [
        ArtifactMetaData(**a) if isinstance(a, dict) else ArtifactMetaData.model_validate(a)
        for a in raw
    ]
    return ApiResponse(status="success", data=ArtifactListData(artifacts=artifacts))


@router.get("/{artifact_name}/{version}/download", response_model=ApiResponse[DownloadUrlData])
def download_artifact(artifact_name: str, version: str):
    """Returns a pre-signed MinIO download URL rather than redirecting directly.

    This is more appropriate for versioned API consumers who need to inspect
    or forward the URL without following redirects.
    """
    svc = get_service("artifact")
    object_key = f"{artifact_name}/{version}/image.tar"
    try:
        url = svc.minio_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": svc.bucket_name, "Key": object_key},
            ExpiresIn=3600,
        )
        return ApiResponse(
            status="success",
            data=DownloadUrlData(url=url, expires_in=3600),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
