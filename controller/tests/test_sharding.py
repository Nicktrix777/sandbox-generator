import os
import hashlib
import sys
from pathlib import Path

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from infrastructure.sharding import get_num_shards, get_shard_for_session, get_workspace_path


def test_get_num_shards_uses_default_and_cache(monkeypatch):
    monkeypatch.delenv("NUM_SHARDS", raising=False)
    get_num_shards.cache_clear()
    assert get_num_shards() == 1


def test_get_shard_for_session_is_deterministic(monkeypatch):
    monkeypatch.setenv("NUM_SHARDS", "4")
    get_num_shards.cache_clear()
    session_id = "session-123"
    first = get_shard_for_session(session_id)
    second = get_shard_for_session(session_id)
    assert first == second
    assert 0 <= first < 4


def test_get_workspace_path_includes_shard(monkeypatch, tmp_path):
    monkeypatch.setenv("NUM_SHARDS", "4")
    get_num_shards.cache_clear()
    path = get_workspace_path("session-456", str(tmp_path))
    assert path.startswith(str(tmp_path) + "/")
    parts = Path(path).parts
    assert parts[-2] == str(get_shard_for_session("session-456"))
    assert parts[-1] == "session-456"


def test_sharding_distribution(monkeypatch):
    monkeypatch.setenv("NUM_SHARDS", "4")
    get_num_shards.cache_clear()
    shards = {get_shard_for_session(f"session-{i}") for i in range(100)}
    assert shards == {0, 1, 2, 3}
