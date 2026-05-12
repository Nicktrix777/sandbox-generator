"""
filesystem/tests/test_secure_fs.py — Unit tests for SecureFilesystem.
Migrated from tests/test_filesystem.py.
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import pytest
from filesystem.secure_fs import SecureFilesystem, FilesystemSecurityError


@pytest.fixture
def fs(tmp_path):
    return SecureFilesystem(tmp_path)


def test_write_and_read(fs):
    fs.write_file("a/b.txt", "hello")
    assert fs.read_file("a/b.txt") == "hello"


def test_delete(fs):
    fs.write_file("c.txt", "data")
    fs.delete_file("c.txt")
    with pytest.raises(FileNotFoundError):
        fs.read_file("c.txt")


def test_nonexistent_read(fs):
    with pytest.raises(FileNotFoundError):
        fs.read_file("nope.txt")


def test_absolute_path_blocked(fs):
    with pytest.raises(FilesystemSecurityError):
        fs.read_file("/etc/passwd")


def test_traversal_blocked(fs):
    with pytest.raises(FilesystemSecurityError):
        fs.read_file("../../etc/passwd")


def test_symlink_escape(fs, tmp_path):
    target = tmp_path.parent / "secret.txt"
    target.write_text("secret")
    link = tmp_path / "link.txt"
    link.symlink_to(target)
    with pytest.raises(FilesystemSecurityError):
        fs.read_file("link.txt")
