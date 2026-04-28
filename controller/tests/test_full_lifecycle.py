import os

import sys
# ensure controller package importable
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from controller.orchestrator import RuntimeOrchestrator


def test_full_session_lifecycle(tmp_path):
    # configure env to use temporary workspace/audit
    os.environ["WORKSPACE_PATH"] = str(tmp_path)
    os.environ["AUDIT_PATH"] = str(tmp_path / "audit")

    orch = RuntimeOrchestrator()

    # create session via orchestrator
    session_id = orch.create_session(user_id="integration-test", image="python:3.11-slim", ttl_minutes=5)
    assert session_id is not None

    # filesystem write/read
    orch.write_file(session_id, "hello.txt", "world")
    assert orch.read_file(session_id, "hello.txt") == "world"

    # list files at root should include hello.txt
    entries = orch.list_files(session_id, "")
    assert "hello.txt" in entries

    # apply patch to modify file
    patch = """
--- hello.txt
+++ hello.txt
@@
-world
+universe
"""
    orch.apply_patch(session_id, "hello.txt", patch)
    assert "universe" in orch.read_file(session_id, "hello.txt")

    # run code in sandbox (without docker thanks to workspace_path)
    output = orch.run_python(session_id, 'print("ok")')
    assert "ok" in output

    # stop session
    orch.stop_session(session_id)
    # session state should be STOPPED in registry
    sess = orch.registry.get_session(session_id)
    assert sess["state"] == "STOPPED"

    # reaper run once should not crash
    orch.run_reaper_once()

    # health
    assert orch.system_health()["healthy"]


# simple API integration checks using FastAPI test client
from fastapi.testclient import TestClient


def test_api_routes(tmp_path, monkeypatch):
    # configure same environment and create fresh orchestrator used by server
    import os
    os.environ["WORKSPACE_PATH"] = str(tmp_path)
    os.environ["AUDIT_PATH"] = str(tmp_path / "audit")

    from api import server
    client = TestClient(server.app)

    # create session via API
    # image may be omitted; controller will default to a base runtime
    resp = client.post("/sessions/", json={"user_id": "u"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    sid = data["data"]["session_id"]

    # write a file
    resp = client.post("/filesystem/file", json={"session_id": sid, "path": "a.txt", "content": "x"})
    assert resp.status_code == 200

    # read file
    resp = client.get("/filesystem/file", params={"session_id": sid, "path": "a.txt"})
    assert resp.json()["data"]["content"] == "x"

    # build image via API (non-stream) to ensure path works
    # first write Dockerfile
    resp = client.post("/filesystem/file", json={"session_id": sid, "path": "Dockerfile", "content": "FROM alpine\nCMD echo hi"})
    assert resp.status_code == 200

    resp = client.post("/docker/build", json={"session_id": sid})
    assert resp.status_code == 200
    img = resp.json()["data"]["image"]
    assert img.startswith("engine-image-")

    # streaming build should also work (should produce some output lines)
    # create another workspace to avoid rebuilding same session
    resp2 = client.post("/sessions/", json={"user_id": "u", "image": "python:3.11-slim"})
    sid2 = resp2.json()["data"]["session_id"]
    # write simple Dockerfile again
    client.post("/filesystem/file", json={"session_id": sid2, "path": "Dockerfile", "content": "FROM alpine\nCMD echo hi"})
    # record current container id so we can detect restart
    initial = client.get(f"/sessions/{sid2}/logs").json()
    # stream using TestClient.stream context manager
    with client.stream("POST", "/docker/build/stream", json={"session_id": sid2}) as stream_resp:
        output_lines = []
        for chunk in stream_resp.iter_text():
            output_lines.append(chunk)
    assert any("FROM" in line or "Step" in line for line in output_lines)
    # after streaming build the container should have been restarted
    # (logs endpoint will show error until new container starts, so we just
    # verify there is a non-empty response later)
    import time
    time.sleep(0.5)
    post = client.get(f"/sessions/{sid2}/logs").json()
    assert post != initial

    # build the image for the same session (acts as rebuild)
    client.post("/filesystem/file", json={"session_id": sid, "path": "Dockerfile", "content": "FROM alpine\nCMD echo rebuilt"})
    build_resp = client.post("/docker/build", json={"session_id": sid})
    assert build_resp.status_code == 200
    assert build_resp.json()["data"]["image"].startswith("engine-image-")

    # after build, container should have restarted; wait briefly then fetch logs
    import time
    time.sleep(1)
    log_resp = client.get(f"/sessions/{sid}/logs")
    assert log_resp.status_code == 200

    # cleanup
    resp = client.delete(f"/sessions/{sid}")
    assert resp.status_code == 200

