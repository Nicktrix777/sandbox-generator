from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from orchestrator import get_orchestrator, SessionNotFoundError
from core.filesystem import FilesystemSecurityError

router = APIRouter()


class ReadFileRequest(BaseModel):
    session_id: str
    path: str


class WriteFileRequest(BaseModel):
    session_id: str
    path: str
    content: str


class DeleteFileRequest(BaseModel):
    session_id: str
    path: str


class ListFilesRequest(BaseModel):
    session_id: str
    path: str = ""


@router.get("/file")
def read_file(session_id: str, path: str):
    try:
        content = get_orchestrator().read_file(session_id, path)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FilesystemSecurityError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "success", "data": {"content": content}}


@router.post("/file")
def write_file(req: WriteFileRequest):
    try:
        get_orchestrator().write_file(req.session_id, req.path, req.content)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FilesystemSecurityError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "success", "data": {"path": req.path}}


@router.delete("/file")
def delete_file(req: DeleteFileRequest):
    try:
        get_orchestrator().delete_file(req.session_id, req.path)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"status": "success", "data": {"path": req.path}}


@router.get("/list")
def list_files(session_id: str, path: str = ""):
    try:
        entries = get_orchestrator().list_files(session_id, path)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FilesystemSecurityError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "success", "data": {"entries": entries}}

