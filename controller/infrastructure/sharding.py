import os
import hashlib
from functools import lru_cache


@lru_cache(maxsize=1)
def get_num_shards() -> int:
    """Returns NUM_SHARDS env var, defaults to 1 for local dev."""
    return int(os.getenv("NUM_SHARDS", "1"))


def get_shard_for_session(session_id: str) -> int:
    """
    Deterministically assign session to a shard using hash modulo.

    Returns 0 for num_shards=1 (all sessions go to shard 0).
    Returns 0..N-1 for production (distributed across shards).

    This function is deterministic: same session_id always maps to same shard.
    """
    num_shards = get_num_shards()
    if num_shards < 1:
        raise ValueError(f"NUM_SHARDS must be >= 1, got {num_shards}")

    hash_value = int(hashlib.md5(session_id.encode()).hexdigest(), 16)
    return hash_value % num_shards


def get_workspace_path(session_id: str, workspace_root: str) -> str:
    """
    Returns the sharded workspace path for a session.

    Format: {workspace_root}/{shard_id}/{session_id}/

    For local dev (num_shards=1): {workspace_root}/0/{session_id}/
    For production (num_shards=16): {workspace_root}/0..15/{session_id}/
    """
    shard_id = get_shard_for_session(session_id)
    return f"{workspace_root}/{shard_id}/{session_id}"
