import sys, os

# make sure the controller package is importable when pytest runs tests
# from the project root or from the tests directory itself.  We cannot
# rely on relative imports because pytest executes test modules as
# top-level scripts, which causes ".." imports to fail.
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from controller.tools.docker_tools import DockerSessionManager


def test_create_and_stop_session(tmp_path):

    manager = DockerSessionManager(workspace_root=tmp_path)

    session_id = manager.create_session(
        user_id="test-user",
        # omit image to exercise defaulting
        image=None,
        ttl_minutes=1
    )

    assert session_id is not None

    session = manager.registry.get_session(session_id)

    assert session["user_id"] == "test-user"

    manager.stop_session(session_id)

    updated = manager.registry.get_session(session_id)

    assert updated["state"] == "STOPPED"
def test_build_image_and_stream(tmp_path):
    # create manager and a workspace
    import uuid
    manager = DockerSessionManager(workspace_root=tmp_path)
    
    session_id = str(uuid.uuid4())
    ws = tmp_path / session_id
    ws.mkdir()

    # ensure registry has an entry so update_image can succeed
    manager.registry.create_session(
        session_id=session_id,
        container_id="",
        user_id="test-user",
        expires_at="2099-01-01T00:00:00Z",
        image=""
    )

    # write minimal Dockerfile
    (ws / "Dockerfile").write_text("FROM alpine\nCMD echo hi")

    # stream the build logs
    logs = list(manager.build_image_with_logs(session_id))
    assert any("FROM" in l or "Step" in l or "Successfully" in l for l in logs)

    # ensure registry updated
    session = manager.registry.get_session(session_id)
    assert session["image"].startswith("engine-image-")

    # build_image wrapper returns same tag
    assert manager.build_image(session_id) == session["image"]

    # now simulate rebuild: change Dockerfile and restart same session via build
    (ws / "Dockerfile").write_text("FROM alpine\nCMD echo rebuilt")

    new_image = manager.build_image(session_id)
    assert new_image.startswith("engine-image-")
    # container should have restarted (new ID)
    new_session = manager.registry.get_session(session_id)
    assert new_session["container_id"] != ""




