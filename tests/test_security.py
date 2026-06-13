"""Tests for CommandExecutor and WorkspaceManager."""
import pytest
import tempfile
import os
import shutil
from pathlib import Path
from services.security.command_executor import (
    CommandExecutor,
    CommandResult,
    CommandError,
    SecurityError,
    _validate_command,
    WHITE_LIST,
    BLACK_LIST,
)
from services.security.workspace_manager import (
    WorkspaceManager,
    WorkspaceIsolationError,
    SecurityError as WsSecurityError,
)


@pytest.fixture
def tmp_workspaces():
    """Replace WORKSPACES_DIR with a temp dir for isolation."""
    tmp = tempfile.mkdtemp()
    original = WorkspaceManager.BASE_DIR
    WorkspaceManager.BASE_DIR = Path(tmp)
    yield tmp
    WorkspaceManager.BASE_DIR = original
    shutil.rmtree(tmp, ignore_errors=True)


class TestValidateCommand:
    def test_whitelist_allows_safe_commands(self):
        base = _validate_command("python script.py")
        assert base == "python"
        base = _validate_command("ls -la")
        assert base == "ls"
        base = _validate_command("git status")
        assert base == "git"

    def test_blacklist_blocks_dangerous(self):
        for cmd in ["rm -rf /", "sudo rm -rf", "dd if=/dev/zero", "kill -9 1"]:
            with pytest.raises(SecurityError):
                _validate_command(cmd)

    def test_unknown_commands_rejected(self):
        with pytest.raises(SecurityError, match="не входит в белый список"):
            _validate_command("boguscommand --help")
        with pytest.raises(SecurityError):
            _validate_command("xyzzy")

    def test_pipes_and_chains_blocked(self):
        with pytest.raises(SecurityError):
            _validate_command("python script.py | grep foo")
        with pytest.raises(SecurityError):
            _validate_command("python script.py; rm -rf /")
        with pytest.raises(SecurityError):
            _validate_command("echo hello && rm -rf /")

    def test_substitution_blocked(self):
        with pytest.raises(SecurityError):
            _validate_command("echo $(whoami)")
        with pytest.raises(SecurityError):
            _validate_command("echo `whoami`")


class TestCommandExecutor:
    @pytest.mark.asyncio
    async def test_run_simple(self):
        executor = CommandExecutor()
        result = await executor.run_list(["python", "-c", "print('hello')"], timeout=10)
        assert result.exit_code == 0
        assert "hello" in result.stdout

    @pytest.mark.asyncio
    async def test_run_unknown_command(self):
        executor = CommandExecutor()
        with pytest.raises(SecurityError):
            await executor.run("wget evil.com")

    @pytest.mark.asyncio
    async def test_run_blocked_command(self):
        executor = CommandExecutor()
        with pytest.raises(SecurityError):
            await executor.run("rm -rf /")

    @pytest.mark.asyncio
    async def test_timeout_caught(self):
        import tempfile, os
        tmp = tempfile.mkdtemp()
        script_path = os.path.join(tmp, "sleepy.py")
        with open(script_path, "w") as f:
            f.write("import time\ntime.sleep(10)\n")
        try:
            executor = CommandExecutor(timeout=0.5)
            result = await executor.run_list(["python", script_path])
            assert result.timed_out is True, f"Expected timeout, got: {result}"
            assert "Timeout" in result.stderr
        finally:
            try:
                os.unlink(script_path)
                os.rmdir(tmp)
            except OSError:
                pass


class TestWorkspaceManager:
    def test_user_dir_created(self, tmp_workspaces):
        user_dir = WorkspaceManager.user_dir(999)
        assert user_dir.exists()
        assert str(999) in str(user_dir)

    def test_project_dir_created(self, tmp_workspaces):
        proj = WorkspaceManager.project_dir(999, "test-project")
        assert proj.exists()
        assert "test-project" in str(proj)

    def test_project_dir_sanitizes_name(self, tmp_workspaces):
        proj = WorkspaceManager.project_dir(999, "my cool project!")
        assert proj.exists()
        assert "my_cool_project" in str(proj)

    def test_write_and_read_file(self, tmp_workspaces):
        path = WorkspaceManager.write_file(999, "hello.txt", "world")
        assert path.exists()
        assert WorkspaceManager.read_file(999, "hello.txt") == "world"

    def test_write_nested_file(self, tmp_workspaces):
        WorkspaceManager.write_file(999, "src/app/main.py", "print('hi')")
        assert WorkspaceManager.read_file(999, "src/app/main.py") == "print('hi')"

    def test_delete_file(self, tmp_workspaces):
        WorkspaceManager.write_file(999, "temp.txt", "data")
        assert WorkspaceManager.delete_file(999, "temp.txt") is True
        assert not (WorkspaceManager.BASE_DIR / str(999) / "temp.txt").exists()

    def test_delete_nonexistent(self, tmp_workspaces):
        assert WorkspaceManager.delete_file(999, "nope.txt") is False

    def test_path_traversal_blocked(self, tmp_workspaces):
        with pytest.raises(WorkspaceIsolationError):
            WorkspaceManager.resolve(999, "../../etc/passwd")
        with pytest.raises(WorkspaceIsolationError):
            WorkspaceManager.resolve(999, "../other_user/secret.txt")

    def test_write_outside_workspace_blocked(self, tmp_workspaces):
        with pytest.raises(WorkspaceIsolationError):
            WorkspaceManager.write_file(999, "../../escape.txt", "hack")

    def test_list_files(self, tmp_workspaces):
        WorkspaceManager.write_file(999, "a.txt", "1")
        WorkspaceManager.write_file(999, "sub/b.txt", "2")
        files = WorkspaceManager.list_files(999)
        assert len(files) == 2

    def test_project_tree(self, tmp_workspaces):
        WorkspaceManager.write_file(999, "main.py", "x")
        tree = WorkspaceManager.project_tree(999)
        assert "main.py" in tree

    def test_copy_file(self, tmp_workspaces):
        WorkspaceManager.write_file(999, "src.txt", "data")
        dst = WorkspaceManager.copy_file(999, "src.txt", "dst.txt")
        assert dst.exists()
        assert WorkspaceManager.read_file(999, "dst.txt") == "data"

    def test_move_file(self, tmp_workspaces):
        WorkspaceManager.write_file(999, "src.txt", "data")
        dst = WorkspaceManager.move_file(999, "src.txt", "moved/dst.txt")
        assert dst.exists()
        assert not (WorkspaceManager.BASE_DIR / str(999) / "src.txt").exists()
        assert WorkspaceManager.read_file(999, "moved/dst.txt") == "data"

    def test_delete_project(self, tmp_workspaces):
        WorkspaceManager.project_dir(999, "myapp")
        WorkspaceManager.write_file(999, "myapp/main.py", "x")
        assert WorkspaceManager.delete_project(999, "myapp") is True
        assert not (WorkspaceManager.BASE_DIR / str(999) / "myapp").exists()
