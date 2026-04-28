from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from orchestrator import get_orchestrator, SessionNotFoundError
from tools.patch_engine import PatchValidationError
from core.filesystem import FilesystemSecurityError

router = APIRouter()


class ApplyPatchRequest(BaseModel):
    session_id: str
    file_path: str
    diff: str


class DryRunRequest(BaseModel):
    session_id: str
    file_path: str
    diff: str


@router.post("/apply")
def apply_patch(req: ApplyPatchRequest):
    try:
        get_orchestrator().apply_patch(req.session_id, req.file_path, req.diff)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (PatchValidationError, FilesystemSecurityError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "success", "data": {"file_path": req.file_path}}


@router.post("/dry-run")
def dry_run(req: DryRunRequest):
    try:
        result = get_orchestrator().dry_run_patch(req.session_id, req.file_path, req.diff)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (PatchValidationError, FilesystemSecurityError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "success", "data": {"result": result}}

