import os
import signal
from core.platform.base import BasePlatform


class LinuxPlatform(BasePlatform):
    name = "linux"

    def get_shell(self) -> str:
        return os.environ.get("SHELL", "sh")

    def get_terminal_cmd(self, cmd: str) -> list[str]:
        return [self.get_shell(), "-c", cmd]

    def get_python_cmd(self) -> str:
        # Используем sys.executable (текущий .venv python) вместо "python3" из PATH,
        # чтобы гарантировать запуск из того же окружения
        import sys
        return sys.executable or "python3"

    def open_file(self, path: str) -> None:
        import subprocess
        subprocess.Popen(["xdg-open", path])

    def kill_process(self, pid: int) -> None:
        import os as _os
        try:
            _os.killpg(os.getpgid(pid), signal.SIGKILL)
        except (ProcessLookupError, OSError):
            pass
