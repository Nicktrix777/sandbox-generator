from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

import sys
# ensure controller package is importable
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from controller.core.filesystem import SecureFilesystem, FilesystemSecurityError, WORKSPACE_ROOT


# fixture not required; we pass workspace explicitly to constructor


def test_write_and_read(tmp_path):
    fs = SecureFilesystem(workspace_root=tmp_path)
    fs.write_file("foo/bar.txt", "hello")
    assert (tmp_path / "foo" / "bar.txt").read_text() == "hello"
    assert fs.read_file("foo/bar.txt") == "hello"


def test_delete(tmp_path):
    fs = SecureFilesystem(workspace_root=tmp_path)
    fs.write_file("x.txt", "data")
    assert (tmp_path / "x.txt").exists()
    fs.delete_file("x.txt")
    assert not (tmp_path / "x.txt").exists()


def test_nonexistent_read(tmp_path):
    fs = SecureFilesystem(workspace_root=tmp_path)
    with pytest.raises(FileNotFoundError):
        fs.read_file("missing.txt")


def test_nonexistent_delete(tmp_path):
    fs = SecureFilesystem(workspace_root=tmp_path)
    with pytest.raises(FileNotFoundError):
        fs.delete_file("doesnotexist")


def test_absolute_path_not_allowed(tmp_path):
    fs = SecureFilesystem(workspace_root=tmp_path)
    with pytest.raises(FilesystemSecurityError):
        fs.write_file("/etc/passwd", "bad")


def test_traversal_blocked(tmp_path):
    fs = SecureFilesystem(workspace_root=tmp_path)
    with pytest.raises(FilesystemSecurityError):
        fs.write_file("../outside.txt", "oops")


# additional tests for symlink bypass: create symlink inside workspace pointing outside

def test_symlink_escape(tmp_path):
    outside = tmp_path.parent / "outside"
    outside.write_text("secret")
    (tmp_path / "link").symlink_to(outside)

    fs = SecureFilesystem(workspace_root=tmp_path)
    # writing through symlink without resolution allowed should fail
    with pytest.raises(FilesystemSecurityError):
        fs.write_file("link/evil.txt", "data")
