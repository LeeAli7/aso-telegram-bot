import os
import subprocess
import signal
from typing import Optional
from core.platform.base import BasePlatform


class WindowsPlatform(BasePlatform):
    name = "windows"

    def get_shell(self) -> str:
        return os.environ.get("COMSPEC", "cmd.exe")

    def get_terminal_cmd(self, cmd: str) -> list[str]:
        return [self.get_shell(), "/c", cmd]

    def get_python_cmd(self) -> str:
        return "python"

    def open_file(self, path: str) -> None:
        os.startfile(path)

    def kill_process(self, pid: int) -> None:
        try:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, timeout=5)
        except subprocess.TimeoutExpired:
            pass

    def run_command(
        self, cmd: list[str], cwd: Optional[str] = None,
        timeout: Optional[float] = None, **kwargs
    ) -> subprocess.CompletedProcess:
        if "shell" in kwargs:
            kwargs.pop("shell")
        return subprocess.run(cmd, cwd=cwd, timeout=timeout, **kwargs)
