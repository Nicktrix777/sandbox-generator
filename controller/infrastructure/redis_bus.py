"""
infrastructure/redis_bus.py — Redis Event Bus and State Store

Handles publishing jobs to Redis Streams and updating Job state Hashes.
"""
import os
import json
import uuid
import redis
import asyncio
from typing import Dict, Any, Optional
from datetime import datetime, timezone

from infrastructure.logging import get_logger

logger = get_logger(__name__)

class RedisBus:
    def __init__(self, redis_url: str = None):
        if redis_url is None:
            redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379/1")
        self.client = redis.Redis.from_url(redis_url, decode_responses=True)
        self.logger = logger

    def ping(self):
        return self.client.ping()

    # ---------------------------------------------------------
    # Job State Management (Hashes)
    # ---------------------------------------------------------

    def create_job(self, session_id: str, action: str, payload: Dict[str, Any]) -> str:
        job_id = str(uuid.uuid4())
        job_data = {
            "job_id": job_id,
            "session_id": session_id,
            "action": action,
            "status": "pending",
            "payload": json.dumps(payload),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "output": "",
            "attempt_count": 0
        }
        self.client.hset(f"job:{job_id}", mapping=job_data)
        self.client.expire(f"job:{job_id}", 86400)
        return job_id

    def update_job(self, job_id: str, status: str, output: str = None):
        updates = {"status": status, "updated_at": datetime.now(timezone.utc).isoformat()}
        if output is not None:
            updates["output"] = output
        self.client.hset(f"job:{job_id}", mapping=updates)

    def increment_attempt_count(self, job_id: str) -> int:
        return self.client.hincrby(f"job:{job_id}", "attempt_count", 1)

    def get_job(self, job_id: str) -> Optional[Dict[str, str]]:
        job = self.client.hgetall(f"job:{job_id}")
        if not job:
            return None
        return job

    def append_output_chunk(self, job_id: str, chunk: str):
        key = f"job:{job_id}:output"
        self.client.rpush(key, chunk)
        self.client.expire(key, 3600)

    def stream_output(self, job_id: str):
        key = f"job:{job_id}:output"
        last_index = 0
        import asyncio
        async def _stream():
            while True:
                job = self.get_job(job_id)
                if not job:
                    yield f"data: {json.dumps({'error': 'job not found'})}\n\n"
                    break
                    
                chunks = self.client.lrange(key, last_index, -1)
                for chunk in chunks:
                    yield f"data: {json.dumps({'chunk': chunk})}\n\n"
                    last_index += 1
                    
                if job["status"] in ("completed", "failed", "dead"):
                    yield f"data: {json.dumps({'status': job['status']})}\n\n"
                    break
                    
                await asyncio.sleep(0.1)
        return _stream()

    # ---------------------------------------------------------
    # Event Queue (Streams)
    # ---------------------------------------------------------

    def publish_job(self, queue_name: str, session_id: str, action: str, payload: Dict[str, Any]) -> str:
        """
        Create a job state hash and push the job ID to the execution stream.
        """
        job_id = self.create_job(session_id, action, payload)
        
        # Publish to the stream
        self.client.xadd(queue_name, {"job_id": job_id, "action": action})
        self.logger.info("job_published", extra={"job_id": job_id, "queue": queue_name, "action": action})
        
        return job_id

    def emit_event(self, event_type: str, payload: dict):
        event_data = {
            "type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": json.dumps(payload)
        }
        self.client.xadd("sandbox_events", event_data)
        # Log key names only — values may contain PII or sensitive data
        self.logger.debug(
            "event_emitted",
            extra={
                "event": "event_emitted",
                "event_type": event_type,
                "payload_keys": list(payload.keys()),
            },
        )

    # ---------------------------------------------------------
    # Consumer Helpers
    # ---------------------------------------------------------

    def ensure_consumer_group(self, stream_key: str, group_name: str):
        """Ensure the consumer group exists before reading."""
        try:
            self.client.xgroup_create(stream_key, group_name, id="0", mkstream=True)
            self.logger.info("consumer_group_created", extra={"group": group_name, "stream": stream_key})
        except redis.exceptions.ResponseError as e:
            if "BUSYGROUP" in str(e):
                pass # Group already exists
            else:
                raise
