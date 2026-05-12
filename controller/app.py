"""
app.py — Application entry point and dependency-injection container.

Wires all domain services together and mounts the versioned router.
Tests can override any individual service by patching at this level.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from sqlalchemy import text

from infrastructure.logging import get_logger
from infrastructure.redis_bus import RedisBus
from sessions.registry import SessionRegistry
from sessions.service import SessionService
from execution.docker_manager import DockerSessionManager
from execution.sandbox import Sandbox
from execution.service import ExecutionService
from filesystem.secure_fs import SecureFilesystem
from filesystem.patch_engine import PatchEngine
from filesystem.service import FilesystemService
from artifacts.service import ArtifactService
from metrics.repository import PostgresMetricsRepository
from infrastructure.db import init_db
from git_ops.service import GitService

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Service registry — single source of truth for all wired-up instances
# ---------------------------------------------------------------------------

_services: dict = {}


def _build_services() -> dict:
    workspace_root = Path(os.environ.get("WORKSPACE_PATH", "/workspace"))
    audit_root = Path(os.environ.get("AUDIT_PATH", "/audit"))
    audit_root.mkdir(parents=True, exist_ok=True)

    redis_bus = RedisBus()

    registry = SessionRegistry(redis_bus.client)
    metrics = PostgresMetricsRepository()
    docker = DockerSessionManager(workspace_root)
    docker.registry = registry

    sandbox = Sandbox(workspace_path=workspace_root)
    fs = SecureFilesystem(workspace_root)
    patch_engine = PatchEngine(fs)

    session_svc = SessionService(registry=registry, docker=docker, metrics=metrics, redis_bus=redis_bus)
    execution_svc = ExecutionService(sandbox=sandbox, docker=docker, metrics=metrics, session_service=session_svc, redis_bus=redis_bus)
    filesystem_svc = FilesystemService(fs=fs, patch_engine=patch_engine, session_service=session_svc)
    artifact_svc = ArtifactService(
        artifact_path=audit_root / "artifacts",
        docker=docker,
        session_service=session_svc,
        redis_bus=redis_bus,
    )
    git_svc = GitService(session_service=session_svc, redis_bus=redis_bus)

    return {
        "session": session_svc,
        "execution": execution_svc,
        "filesystem": filesystem_svc,
        "artifact": artifact_svc,
        "git": git_svc,
        "metrics": metrics,
        "redis_bus": redis_bus,
    }


def get_service(name: str):
    return _services[name]


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    global _services
    init_db()
    _services = _build_services()
    _services["session"].start_reaper()
    logger.info("sandbox_service_started", extra={"event": "sandbox_service_started"})
    yield
    logger.info("sandbox_service_stopped", extra={"event": "sandbox_service_stopped"})


app = FastAPI(
    title="Sandbox Generator",
    description="Secure, isolated code execution and artifact export service.",
    version="1.0.0",
    lifespan=lifespan,
    # Swagger UI and OpenAPI schema live under the versioned prefix
    docs_url="/api/v1/docs",
    redoc_url="/api/v1/redoc",
    openapi_url="/api/v1/openapi.json",
)

# ---------------------------------------------------------------------------
# Mount versioned router  (all domain routes live under /api/v1/*)
# ---------------------------------------------------------------------------

from api_v1.router import v1_router  # noqa: E402 — import after app creation to avoid circular refs
from infrastructure.logging import RequestLoggingMiddleware  # noqa: E402

app.add_middleware(RequestLoggingMiddleware)
app.include_router(v1_router)

# ---------------------------------------------------------------------------
# Infrastructure / health endpoints  (intentionally outside the /api/v1 prefix)
# ---------------------------------------------------------------------------

from infrastructure.db import engine  # noqa: E402


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "sandbox-generator", "version": "1.0.0"}


@app.get("/health/deep", tags=["system"])
def deep_health():
    status: dict = {"status": "ok", "version": "1.0.0", "checks": {}}

    # Docker
    try:
        docker_manager = get_service("session").docker
        docker_manager._docker().api.ping()
        status["checks"]["docker"] = "up"
    except Exception as e:
        status["checks"]["docker"] = f"down: {e}"
        status["status"] = "degraded"

    # Redis
    try:
        redis_bus = get_service("redis_bus")
        redis_bus.ping()
        status["checks"]["redis"] = "up"
    except Exception as e:
        status["checks"]["redis"] = f"down: {e}"
        status["status"] = "degraded"

    # Postgres
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        status["checks"]["postgres"] = "up"
    except Exception as e:
        status["checks"]["postgres"] = f"down: {e}"
        status["status"] = "degraded"

    # MinIO
    try:
        artifact_svc = get_service("artifact")
        artifact_svc.minio_client.head_bucket(Bucket=artifact_svc.bucket_name)
        status["checks"]["minio"] = "up"
    except Exception as e:
        status["checks"]["minio"] = f"down: {e}"
        status["status"] = "degraded"

    return status
