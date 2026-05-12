"""
sessions/tests/test_registry.py — Unit tests for SessionRegistry.
Migrated from tests/test_session_registry.py.
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import pytest
from datetime import datetime, timezone, timedelta
from sessions.registry import SessionRegistry
from sessions.models import SessionState


class MockRedis:
    def __init__(self):
        self.data = {}

    def hset(self, name, key=None, value=None, mapping=None):
        if name not in self.data:
            self.data[name] = {}
        if mapping:
            self.data[name].update(mapping)
        elif key is not None and value is not None:
            self.data[name][key] = value

    def exists(self, name):
        return name in self.data

    def hget(self, name, key):
        return self.data.get(name, {}).get(key)

    def hgetall(self, name):
        return self.data.get(name, {})

    def keys(self, pattern):
        prefix = pattern.strip("*")
        return [k for k in self.data.keys() if k.startswith(prefix)]


@pytest.fixture
def reg():
    return SessionRegistry(MockRedis())


def _default_expires():
    return (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()


def test_create_session(reg):
    reg.create_session("s1", "c1", "u1", _default_expires(), "python:3.11-slim")
    s = reg.get_session("s1")
    assert s["user_id"] == "u1"
    assert s["state"] == SessionState.RUNNING.name


def test_update_state(reg):
    reg.create_session("s1", "c1", "u1", _default_expires(), "python:3.11-slim")
    reg.update_state("s1", SessionState.STOPPED)
    assert reg.get_session("s1")["state"] == SessionState.STOPPED.name


def test_stopped_at_set_on_stop(reg):
    reg.create_session("s1", "c1", "u1", _default_expires(), "python:3.11-slim")
    reg.update_state("s1", SessionState.STOPPED)
    assert "stopped_at" in reg.get_session("s1")


def test_stopped_at_set_on_expire(reg):
    reg.create_session("s1", "c1", "u1", _default_expires(), "python:3.11-slim")
    reg.update_state("s1", SessionState.EXPIRED)
    assert "stopped_at" in reg.get_session("s1")


def test_get_active_minutes_running(reg):
    created = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    reg.create_session("s1", "c1", "u1", _default_expires(), "python:3.11-slim")
    reg.redis.hset("session:s1", "created_at", created)
    assert reg.get_active_minutes("s1") >= 4.9


def test_get_active_minutes_stopped(reg):
    created = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    stopped = datetime.now(timezone.utc).isoformat()
    reg.create_session("s1", "c1", "u1", _default_expires(), "python:3.11-slim")
    reg.redis.hset("session:s1", mapping={
        "created_at": created,
        "stopped_at": stopped,
        "state": SessionState.STOPPED.name
    })
    assert 9.9 <= reg.get_active_minutes("s1") <= 10.1


def test_missing_session_returns_zero(reg):
    assert reg.get_active_minutes("nonexistent") == 0.0


def test_list_sessions(reg):
    reg.create_session("s1", "c1", "u1", _default_expires(), "python:3.11-slim")
    reg.create_session("s2", "c2", "u2", _default_expires(), "python:3.11-slim")
    assert len(reg.list_sessions()) == 2
