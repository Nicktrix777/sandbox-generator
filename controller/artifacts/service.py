"""
artifacts/service.py — Docker image artifact export.

Owns: export_artifact, list_artifacts.
Depends on: DockerManager, SessionRegistry.
"""
from __future__ import annotations

import json
import uuid
import datetime
import os
import boto3
from pathlib import Path

from infrastructure.logging import get_logger
from metrics.repository import PostgresMetricsRepository


class ArtifactService:
    def __init__(
        self,
        artifact_path: Path,
        docker,          # DockerSessionManager
        session_service, # SessionService
        redis_bus,
    ):
        self.artifact_path = artifact_path
        self.docker = docker
        self.sessions = session_service
        self.redis_bus = redis_bus
        self.logger = get_logger(self.__class__.__name__)
        
        self.bucket_name = "sandbox-artifacts"
        self.minio_client = boto3.client(
            's3',
            endpoint_url=f"http://{os.environ.get('MINIO_ENDPOINT', 'localhost:9000')}",
            aws_access_key_id=os.environ.get('MINIO_ACCESS_KEY', 'minioadmin'),
            aws_secret_access_key=os.environ.get('MINIO_SECRET_KEY', 'minioadmin'),
            region_name="us-east-1"
        )
        try:
            self.minio_client.head_bucket(Bucket=self.bucket_name)
        except Exception:
            try:
                self.minio_client.create_bucket(Bucket=self.bucket_name)
                self.logger.info(
                    "artifact_bucket_created",
                    extra={"event": "artifact_bucket_created", "bucket": self.bucket_name},
                )
            except Exception as e:
                self.logger.warning(
                    "artifact_bucket_creation_failed",
                    extra={
                        "event": "artifact_bucket_creation_failed",
                        "bucket": self.bucket_name,
                        "error": str(e),
                    },
                )

    def export_artifact(
        self,
        session_id: str,
        artifact_name: str,
        version: str,
    ) -> dict:
        """Publish an async job to export the artifact."""
        self.sessions._ensure(session_id)
        job_id = self.redis_bus.publish_job(
            queue_name="sandbox_execution_jobs",
            action="export_artifact",
            session_id=session_id,
            payload={"artifact_name": artifact_name, "version": version}
        )
        self.logger.info(
            "artifact_export_dispatched",
            extra={
                "event": "artifact_export_dispatched",
                "session_id": session_id,
                "artifact_name": artifact_name,
                "version": version,
                "job_id": job_id,
            },
        )
        return {"job_id": job_id, "status": "pending"}

    def export_artifact_sync(
        self,
        session_id: str,
        artifact_name: str,
        version: str,
    ) -> dict:
        """Synchronously export the built Docker image as a versioned artifact .tar."""
        self.sessions._ensure(session_id)
        session = self.sessions.registry.get_session(session_id)

        image_tag = session.get("image")
        if not image_tag or not image_tag.startswith(
            self.docker.IMAGE_PREFIX
        ):
            raise ValueError(
                f"Session {session_id} has no built image to export"
            )

        artifact_dir = self.artifact_path / artifact_name / version
        artifact_dir.mkdir(parents=True, exist_ok=True)
        export_path = artifact_dir / "image.tar"

        self.docker.export_image(image_tag, export_path)

        size_bytes = export_path.stat().st_size
        object_key = f"{artifact_name}/{version}/image.tar"
        
        # Upload to MinIO
        self.minio_client.upload_file(str(export_path), self.bucket_name, object_key)
        
        # Cleanup local tar
        export_path.unlink()

        metadata = {
            "session_id": session_id,
            "name": artifact_name,
            "version": version,
            "bucket_name": self.bucket_name,
            "object_key": object_key,
            "size_bytes": size_bytes,
        }
        
        metrics = PostgresMetricsRepository()
        metrics.record_artifact(metadata)
        
        self.redis_bus.emit_event("sandbox.artifact.exported", metadata)
        
        self.logger.info(
            "artifact_exported",
            extra={
                "event": "artifact_exported",
                "artifact_name": artifact_name,
                "version": version,
            },
        )
        return metadata

    def list_artifacts(self) -> list[dict]:
        """Fetch all artifacts from Postgres database."""
        from infrastructure.db import SessionLocal
        from metrics.models import SandboxArtifact
        with SessionLocal() as db:
            artifacts = db.query(SandboxArtifact).all()
            return [
                {
                    "id": str(a.id),
                    "session_id": a.session_id,
                    "name": a.name,
                    "version": a.version,
                    "bucket_name": a.bucket_name,
                    "object_key": a.object_key,
                    "size_bytes": a.size_bytes,
                    "created_at": a.created_at.isoformat()
                } for a in artifacts
            ]
