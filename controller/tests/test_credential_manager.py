import os
import sys
from datetime import datetime, timezone

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from infrastructure.credential_manager import CredentialManager


def test_credential_manager_store_retrieve_delete(monkeypatch):
    class MockRedis:
        def __init__(self):
            self.db = {}

        def hset(self, name, key=None, value=None, mapping=None):
            if name not in self.db:
                self.db[name] = {}
            if mapping:
                self.db[name].update(mapping)
            if key is not None:
                self.db[name][key] = value

        def hgetall(self, name):
            return self.db.get(name, {})

        def expire(self, name, seconds):
            self.db.setdefault(name + ":ttl", seconds)

        def delete(self, name):
            self.db.pop(name, None)

    mock_redis = MockRedis()
    cred_mgr = CredentialManager(mock_redis)
    cred_mgr.store_credentials("s1", git_token="ABC123")

    creds = cred_mgr.get_credentials("s1")
    assert creds["git_token"] == "ABC123"

    cred_mgr.delete_credentials("s1")
    assert cred_mgr.get_credentials("s1") == {}
