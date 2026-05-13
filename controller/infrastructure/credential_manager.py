import os
import json
from datetime import datetime, timezone
from typing import Optional

from infrastructure.logging import get_logger

logger = get_logger(__name__)


class CredentialManager:
    """
    Manages per-session credentials (git tokens, SSH keys, etc).

    In local dev: stores in Redis with no encryption (for simplicity).
    In production: can be swapped for Vault, AWS Secrets Manager, etc.
    """

    def __init__(self, redis_client):
        self.redis = redis_client
        self.use_vault = os.getenv("VAULT_ENDPOINT") is not None
        if self.use_vault:
            # TODO: initialize vault client
            pass

    def store_credentials(self, session_id: str, git_token: str = None) -> None:
        """Store credentials for a session. Can be called during session creation."""
        credentials = {}
        if git_token:
            credentials["git_token"] = git_token

        if not credentials:
            return  # nothing to store

        key = f"session:{session_id}:credentials"

        if self.use_vault:
            # Production: store in Vault with auto-rotation
            # vault_client.write(f"secret/session/{session_id}", credentials)
            pass
        else:
            # Local: store in Redis (plaintext, TTL-protected)
            self.redis.hset(key, mapping=credentials)
            session = self.redis.hgetall(f"session:{session_id}")
            if session and session.get("expires_at"):
                expires_at = datetime.fromisoformat(session["expires_at"])
                ttl_seconds = int(
                    (expires_at.timestamp() - datetime.now(timezone.utc).timestamp())
                )
                if ttl_seconds > 0:
                    self.redis.expire(key, ttl_seconds)

        logger.info(
            "credentials_stored",
            extra={
                "event": "credentials_stored",
                "session_id": session_id,
                "credential_keys": list(credentials.keys()),
            },
        )

    def get_credentials(self, session_id: str) -> dict:
        """Retrieve credentials for a session."""
        if self.use_vault:
            # Production: fetch from Vault
            # return vault_client.read(f"secret/session/{session_id}").data["data"]
            return {}
        key = f"session:{session_id}:credentials"
        creds = self.redis.hgetall(key)
        return creds if creds else {}

    def delete_credentials(self, session_id: str) -> None:
        """Delete credentials when session expires."""
        if self.use_vault:
            # vault_client.delete(f"secret/session/{session_id}")
            pass
        else:
            key = f"session:{session_id}:credentials"
            self.redis.delete(key)

        logger.info(
            "credentials_deleted",
            extra={"event": "credentials_deleted", "session_id": session_id},
        )
