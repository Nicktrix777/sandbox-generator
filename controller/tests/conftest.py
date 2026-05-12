import pytest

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

    def exists(self, name):
        return name in self.db

    def hgetall(self, name):
        return self.db.get(name, {})

    def hget(self, name, key):
        return self.db.get(name, {}).get(key)

    def keys(self, pattern="*"):
        import fnmatch
        return [k for k in self.db.keys() if fnmatch.fnmatch(k, pattern)]

@pytest.fixture
def mock_redis():
    return MockRedis()
