import abc
import platform as _platform
import subprocess
import shutil
from pathlib import Path
from typing import Optional


class BasePlatform(abc.ABC):
    name: str = "unknown"

    @abc.abstractmethod
    def get_shell(self) -> str:
        ...

    @abc.abstractmethod
    def get_terminal_cmd(self, cmd: str) -> list[str]:
        ...

    def get_python_cmd(self) -> str:
        """Возвращает имя Python-исполняемого файла на платформе."""
        import sys
        return sys.executable or "python3"

    def run_command(
        self, cmd: list[str], cwd: Optional[str] = None,
        timeout: Optional[float] = None, **kwargs
    ) -> subprocess.CompletedProcess:
        return subprocess.run(cmd, cwd=cwd, timeout=timeout, **kwargs)

    def open_file(self, path: str) -> None:
        raise NotImplementedError

    def kill_process(self, pid: int) -> None:
        raise NotImplementedError

    def make_archive(self, base_name: str, root_dir: str, fmt: str = "zip") -> str:
        return shutil.make_archive(base_name, fmt, root_dir)

    def extract_archive(self, archive_path: str, extract_dir: str) -> None:
        shutil.unpack_archive(archive_path, extract_dir)

    @staticmethod
    def detect() -> str:
        system = _platform.system().lower()
        if "linux" in system:
            if "termux" in _platform.platform().lower() or Path("/data/data/com.termux").exists():
                return "termux"
            return "linux"
        if "windows" in system:
            return "windows"
        if "darwin" in system:
            return "darwin"
        return system
