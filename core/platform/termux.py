import os
import signal
from core.platform.base import BasePlatform


class TermuxPlatform(BasePlatform):
    name = "termux"

    def get_shell(self) -> str:
        return os.environ.get("SHELL", "bash")

    def get_terminal_cmd(self, cmd: str) -> list[str]:
        return [self.get_shell(), "-c", cmd]

    def get_python_cmd(self) -> str:
        return "python"

    def open_file(self, path: str) -> None:
        import subprocess
        subprocess.Popen(["termux-open", path])

    def kill_process(self, pid: int) -> None:
        import os as _os
        try:
            _os.killpg(os.getpgid(pid), signal.SIGKILL)
        except (ProcessLookupError, OSError):
            pass
