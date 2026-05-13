import os
import sys
from pathlib import Path

import pytest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from filesystem.secure_fs import SecureFilesystem, FilesystemSecurityError
from infrastructure.sharding import get_workspace_path


def test_secure_fs_resolves_sharded_session_path(tmp_path, monkeypatch):
    monkeypatch.setenv("NUM_SHARDS", "1")
    fs = SecureFilesystem(workspace_root=tmp_path)
    session_id = "s1"
    path = str(Path(session_id) / "hello.txt")
    fs.write_file(path, "hi")

    expected_root = Path(get_workspace_path(session_id, str(tmp_path)))
    assert expected_root.joinpath("hello.txt").read_text() == "hi"


def test_secure_fs_blocks_escaping_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("NUM_SHARDS", "1")
    fs = SecureFilesystem(workspace_root=tmp_path)
    session_id = "s1"
    with pytest.raises(FilesystemSecurityError):
        fs.write_file(str(Path(session_id) / "../s2/evil.txt"), "bad")
    with pytest.raises(FilesystemSecurityError):
        fs.write_file(str(Path(session_id) / "../../etc/passwd"), "bad")
