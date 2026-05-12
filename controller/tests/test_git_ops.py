import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock

from app import app
from git_ops.service import GitService

@pytest.fixture
def mock_redis_bus():
    bus = MagicMock()
    bus.publish_job.return_value = "job-123"
    return bus

@pytest.fixture
def mock_session_service():
    svc = MagicMock()
    svc._ensure.return_value = True
    return svc

@pytest.fixture
def git_service(mock_session_service, mock_redis_bus):
    return GitService(session_service=mock_session_service, redis_bus=mock_redis_bus)

def test_git_clone(git_service, mock_redis_bus):
    job_id = git_service.clone("session-1", "https://github.com/test/repo.git", "main")
    assert job_id == "job-123"
    mock_redis_bus.publish_job.assert_called_with(
        queue_name="sandbox_execution_jobs",
        session_id="session-1",
        action="git_clone",
        payload={"repo_url": "https://github.com/test/repo.git", "branch": "main"}
    )

def test_git_status(git_service, mock_redis_bus):
    job_id = git_service.status("session-1")
    assert job_id == "job-123"
    mock_redis_bus.publish_job.assert_called_with(
        queue_name="sandbox_execution_jobs",
        session_id="session-1",
        action="git_status",
        payload={}
    )

def test_git_commit(git_service, mock_redis_bus):
    job_id = git_service.commit("session-1", "test commit", ["file1.txt", "file2.txt"])
    assert job_id == "job-123"
    mock_redis_bus.publish_job.assert_called_with(
        queue_name="sandbox_execution_jobs",
        session_id="session-1",
        action="git_commit",
        payload={"message": "test commit", "paths": ["file1.txt", "file2.txt"]}
    )

def test_git_push(git_service, mock_redis_bus):
    job_id = git_service.push("session-1", "origin", "main")
    assert job_id == "job-123"
    mock_redis_bus.publish_job.assert_called_with(
        queue_name="sandbox_execution_jobs",
        session_id="session-1",
        action="git_push",
        payload={"remote": "origin", "branch": "main"}
    )

def test_git_branch(git_service, mock_redis_bus):
    job_id = git_service.branch("session-1", "create", "feature-branch")
    assert job_id == "job-123"
    mock_redis_bus.publish_job.assert_called_with(
        queue_name="sandbox_execution_jobs",
        session_id="session-1",
        action="git_branch",
        payload={"action": "create", "branch": "feature-branch"}
    )

def test_git_checkout(git_service, mock_redis_bus):
    job_id = git_service.checkout("session-1", "feature-branch", create=True)
    assert job_id == "job-123"
    mock_redis_bus.publish_job.assert_called_with(
        queue_name="sandbox_execution_jobs",
        session_id="session-1",
        action="git_checkout",
        payload={"branch": "feature-branch", "create": True}
    )

def test_git_merge(git_service, mock_redis_bus):
    job_id = git_service.merge("session-1", "feature-branch")
    assert job_id == "job-123"
    mock_redis_bus.publish_job.assert_called_with(
        queue_name="sandbox_execution_jobs",
        session_id="session-1",
        action="git_merge",
        payload={"branch": "feature-branch"}
    )

def test_git_add(git_service, mock_redis_bus):
    job_id = git_service.add("session-1", ["new_file.py"])
    assert job_id == "job-123"
    mock_redis_bus.publish_job.assert_called_with(
        queue_name="sandbox_execution_jobs",
        session_id="session-1",
        action="git_add",
        payload={"paths": ["new_file.py"]}
    )

def test_git_remote(git_service, mock_redis_bus):
    job_id = git_service.remote("session-1", "add", "origin", "https://github.com/test/repo.git")
    assert job_id == "job-123"
    mock_redis_bus.publish_job.assert_called_with(
        queue_name="sandbox_execution_jobs",
        session_id="session-1",
        action="git_remote",
        payload={"action": "add", "name": "origin", "url": "https://github.com/test/repo.git"}
    )

def test_git_pull(git_service, mock_redis_bus):
    job_id = git_service.pull("session-1", "origin", "main")
    assert job_id == "job-123"
    mock_redis_bus.publish_job.assert_called_with(
        queue_name="sandbox_execution_jobs",
        session_id="session-1",
        action="git_pull",
        payload={"remote": "origin", "branch": "main"}
    )
