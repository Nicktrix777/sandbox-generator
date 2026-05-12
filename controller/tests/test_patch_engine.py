import pytest
import sys, os

# make controller importable
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from filesystem.patch_engine import PatchEngine, PatchError
from filesystem.secure_fs import SecureFilesystem, FilesystemSecurityError


def test_patch_modify_file(tmp_path):
    fs = SecureFilesystem(tmp_path)
    engine = PatchEngine(fs)

    fs.write_file("main.py", 'print("hello")\n')

    diff = """
--- main.py
+++ main.py
@@ -1 +1 @@
-print("hello")
+print("hello world")
"""

    engine.apply_patch("main.py", diff)

    result = fs.read_file("main.py")

    assert "hello world" in result
    assert "hello\")" not in result


def test_patch_create_new_file(tmp_path):
    fs = SecureFilesystem(tmp_path)
    engine = PatchEngine(fs)

    diff = """
--- new.py
+++ new.py
@@ -0,0 +1 @@
+print("new file")
"""

    engine.apply_patch("new.py", diff)

    result = fs.read_file("new.py")

    assert "new file" in result


def test_patch_delete_line(tmp_path):
    fs = SecureFilesystem(tmp_path)
    engine = PatchEngine(fs)

    fs.write_file(
        "test.py",
        "print('debug')\nprint('keep')\n"
    )

    diff = """
--- test.py
+++ test.py
@@ -1,2 +1 @@
-print('debug')
 print('keep')
"""

    engine.apply_patch("test.py", diff)

    result = fs.read_file("test.py")

    assert "debug" not in result
    assert "keep" in result


def test_patch_dry_run(tmp_path):
    fs = SecureFilesystem(tmp_path)
    engine = PatchEngine(fs)

    fs.write_file("app.py", "print(1)\n")

    diff = """
--- app.py
+++ app.py
@@ -1 +1 @@
-print(1)
+print(2)
"""

    result = engine.dry_run("app.py", diff)

    # dry run should return modified content
    assert "print(2)" in result

    # original file must remain unchanged
    original = fs.read_file("app.py")

    assert "print(1)" in original


def test_invalid_patch_empty(tmp_path):
    fs = SecureFilesystem(tmp_path)
    engine = PatchEngine(fs)

    with pytest.raises(PatchError):
        engine.apply_patch("file.py", "")


def test_invalid_patch_missing_headers(tmp_path):
    fs = SecureFilesystem(tmp_path)
    engine = PatchEngine(fs)

    diff = """
@@ -1 +1 @@
-print("hello")
+print("hi")
"""

    with pytest.raises(PatchError):
        engine.apply_patch("file.py", diff)


def test_patch_workspace_escape_attempt(tmp_path):
    fs = SecureFilesystem(tmp_path)
    engine = PatchEngine(fs)

    diff = """
--- ../../etc/passwd
+++ ../../etc/passwd
@@ -1 +1 @@
-root:x
+evil
"""

    with pytest.raises(FilesystemSecurityError):
        engine.apply_patch("../../etc/passwd", diff)