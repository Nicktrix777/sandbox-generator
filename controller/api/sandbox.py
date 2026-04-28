from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from orchestrator import get_orchestrator, SessionNotFoundError

router = APIRouter()


class RunCodeRequest(BaseModel):
    session_id: str
    language: str
    command: str


@router.post("/run")
def run_code(req: RunCodeRequest):
    try:
        if req.language == "python":
            out = get_orchestrator().run_python(req.session_id, req.command)
        elif req.language == "bash":
            out = get_orchestrator().run_bash(req.session_id, req.command)
        else:
            raise HTTPException(status_code=400, detail="unsupported language")
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"status": "success", "data": {"output": out}}

