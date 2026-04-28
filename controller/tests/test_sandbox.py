import sys, os

# make controller importable
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from controller.tools.sandbox import Sandbox


def test_python_sandbox_execution(tmp_path):
    sandbox = Sandbox(workspace_path=tmp_path)

    code = """
print("Hello Sandbox")
"""

    result = sandbox.execute(
        workspace_id="test-workspace",
        language="python",
        command=code
    )

    assert "Hello Sandbox" in result["output"]


def test_bash_sandbox_execution(tmp_path):
    sandbox = Sandbox(workspace_path=tmp_path)

    code = """
echo "Bash Sandbox"
"""

    result = sandbox.execute(
        workspace_id="test-workspace",
        language="bash",
        command=code
    )

    assert "Bash Sandbox" in result["output"]

