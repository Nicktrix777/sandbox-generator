from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from fastapi.responses import StreamingResponse

from orchestrator import get_orchestrator, SessionNotFoundError

router = APIRouter()


class BuildImageRequest(BaseModel):
    session_id: str


class BuildImageResponse(BaseModel):
    status: str
    data: dict


@router.post("/build", response_model=BuildImageResponse)
def build_image(req: BuildImageRequest):
    """Build a Docker image from workspace Dockerfile."""
    try:
        image_tag = get_orchestrator().build_image(req.session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return {"status": "success", "data": {"image": image_tag}}


@router.post("/build/stream")
def build_image_stream(req: BuildImageRequest):
    """Stream Docker build logs as plain text."""
    try:
        gen = get_orchestrator().build_image_stream(req.session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    from fastapi.responses import StreamingResponse

    def streamer():
        for line in gen:
            yield line

    return StreamingResponse(streamer(), media_type="text/plain")
