"""filesystem/router.py — File read/write/patch HTTP endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import get_service
from common import ApiResponse, OkData
from filesystem.schemas import (
    FileContentData,
    FileListData,
    PatchRequest,
    PatchResultData,
    WriteFileRequest,
)
from filesystem.secure_fs import FilesystemSecurityError
from sessions.service import SessionNotFoundError

router = APIRouter()


@router.get("/{session_id}/files", response_model=ApiResponse[FileListData])
def list_files(session_id: str, path: str = ""):
    svc = get_service("filesystem")
    try:
        files = svc.list_files(session_id, path)
        return ApiResponse(status="success", data=FileListData(path=path, files=files))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FilesystemSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/{session_id}/files/{path:path}", response_model=ApiResponse[FileContentData])
def read_file(session_id: str, path: str):
    svc = get_service("filesystem")
    metrics = get_service("metrics")
    try:
        content = svc.read_file(session_id, path)
        metrics.record_audit_event({
            "session_id": session_id,
            "event_type": "fs.read",
            "target_path": path,
        })
        return ApiResponse(status="success", data=FileContentData(path=path, content=content))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FilesystemSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.put("/{session_id}/files", response_model=ApiResponse[OkData])
def write_file(session_id: str, req: WriteFileRequest):
    svc = get_service("filesystem")
    metrics = get_service("metrics")
    redis_bus = get_service("redis_bus")
    try:
        svc.write_file(session_id, req.path, req.content)
        metrics.record_audit_event({
            "session_id": session_id,
            "event_type": "fs.write",
            "target_path": req.path,
        })
        redis_bus.emit_event("sandbox.fs.modified", {
            "session_id": session_id,
            "action": "write",
            "path": req.path,
        })
        return ApiResponse(status="success", data=OkData())
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FilesystemSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.delete("/{session_id}/files/{path:path}", response_model=ApiResponse[OkData])
def delete_file(session_id: str, path: str):
    svc = get_service("filesystem")
    metrics = get_service("metrics")
    redis_bus = get_service("redis_bus")
    try:
        svc.delete_file(session_id, path)
        metrics.record_audit_event({
            "session_id": session_id,
            "event_type": "fs.delete",
            "target_path": path,
        })
        redis_bus.emit_event("sandbox.fs.modified", {
            "session_id": session_id,
            "action": "delete",
            "path": path,
        })
        return ApiResponse(status="success", data=OkData())
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FilesystemSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/{session_id}/patch", response_model=ApiResponse[PatchResultData])
def apply_patch(session_id: str, req: PatchRequest):
    svc = get_service("filesystem")
    try:
        svc.apply_patch(session_id, req.file_path, req.diff)
        return ApiResponse(status="success", data=PatchResultData(applied=True))
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{session_id}/patch/dry-run", response_model=ApiResponse[PatchResultData])
def dry_run_patch(session_id: str, req: PatchRequest):
    svc = get_service("filesystem")
    try:
        result = svc.dry_run_patch(session_id, req.file_path, req.diff)
        return ApiResponse(
            status="success",
            data=PatchResultData(applied=True, diff=result),
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
