import json
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from metrics.models import SandboxSession, SandboxExecution, SandboxAuditEvent, SandboxArtifact
from infrastructure.db import SessionLocal

class PostgresMetricsRepository:
    def record_session(self, session_data: dict) -> None:
        with SessionLocal() as db:
            session = SandboxSession(
                session_id=session_data["session_id"],
                user_id=session_data["user_id"],
                image=session_data.get("image", "unknown"),
                state=session_data.get("final_state", "STOPPED"),
                active_minutes=session_data.get("active_minutes")
            )
            db.add(session)
            db.commit()

    def record_execution(self, exec_data: dict) -> None:
        with SessionLocal() as db:
            execution = SandboxExecution(
                job_id=exec_data["job_id"],
                session_id=exec_data["session_id"],
                action=exec_data["action"],
                exit_code=exec_data.get("exit_code"),
                duration_ms=exec_data.get("duration_ms"),
                status=exec_data.get("status", "completed"),
                error_message=exec_data.get("error_message")
            )
            db.add(execution)
            db.commit()

    def record_audit_event(self, event_data: dict) -> None:
        with SessionLocal() as db:
            event = SandboxAuditEvent(
                session_id=event_data["session_id"],
                event_type=event_data["event_type"],
                target_path=event_data["target_path"]
            )
            db.add(event)
            db.commit()

    def record_artifact(self, artifact_data: dict) -> None:
        with SessionLocal() as db:
            artifact = SandboxArtifact(
                session_id=artifact_data["session_id"],
                name=artifact_data["name"],
                version=artifact_data["version"],
                bucket_name=artifact_data["bucket_name"],
                object_key=artifact_data["object_key"],
                size_bytes=artifact_data["size_bytes"]
            )
            db.add(artifact)
            db.commit()
