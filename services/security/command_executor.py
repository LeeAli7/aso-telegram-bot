"""Безопасный исполнитель команд с белым/чёрным списком и лимитами."""
import asyncio
import shlex
import subprocess
import logging
from dataclasses import dataclass, field
from typing import Optional

from services.translations import tr
from core.platform.factory import get_platform

logger = logging.getLogger(__name__)

_PLATFORM = get_platform()

# ── Белый список команд (только эти разрешены) ──
WHITE_LIST: set[str] = {
    "python", "python3", "pip", "pip3",
    "node", "npm", "npx",
    "git",
    "pytest",
    "cat", "head", "tail", "less", "more",
    "ls", "dir", "find", "grep", "rg", "ag",
    "echo", "printf",
    "mkdir", "touch",
    "cp", "mv",
    "wc",
    "sort", "uniq",
    "whoami", "id",
    "pwd",
    "date",
    "uname",
    "which",
    "type",
}

# ── Чёрный список (запрещён даже если в белом по ошибке) ──
BLACK_LIST: set[str] = {
    "rm", "rmdir", "del", "rd",
    "sudo", "doas",
    "shutdown", "reboot", "poweroff", "halt",
    "mkfs", "mkfs.ext4", "mkfs.xfs",
    "dd", "fdisk", "parted",
    "passwd", "chsh", "chfn",
    "kill", "killall", "pkill",
    "su", "login",
    "init", "systemctl",
    "mount", "umount",
    "chmod", "chown", "chattr",
    "wget", "curl",
    "bash", "sh", "zsh", "fish",
    "docker", "podman",
    "cargo", "go", "rustc", "gcc", "clang",
    "telnet", "ssh", "scp", "rsync",
    "nmap", "nc", "netcat",
}

# ── Лимиты по умолчанию ──
DEFAULT_TIMEOUT: float = 60.0
DEFAULT_MAX_OUTPUT_CHARS: int = 16_384


class CommandError(Exception):
    """Ошибка выполнения команды."""


class SecurityError(CommandError):
    """Команда заблокирована политикой безопасности."""


@dataclass
class CommandResult:
    stdout: str = ""
    stderr: str = ""
    exit_code: int = 0
    timed_out: bool = False
    duration: float = 0.0


def _get_base_cmd(cmdline: str) -> str:
    """Извлекает имя базовой команды из строки."""
    return shlex.split(cmdline)[0].lower()


def _validate_command(cmdline: str, lang: str = "ru") -> str:
    """Проверяет команду по white/black листу."""
    parts = shlex.split(cmdline)
    if not parts:
        raise SecurityError(tr(lang, "security_empty_command"))
    base = parts[0].lower()

    # Сначала проверяем чёрный список
    if base in BLACK_LIST:
        raise SecurityError(tr(lang, "security_blacklisted", base=base))

    # Потом белый список
    if base not in WHITE_LIST:
        raise SecurityError(tr(lang, "security_not_whitelisted", base=base))

    # Запрещаем пайпы и цепочки
    for token in parts:
        if any(c in token for c in ("|", ";", "&", "`", "$")):
            raise SecurityError(tr(lang, "security_forbidden_symbol", token=token))
    for part in parts:
        if ">(" in part or "<(" in part or "`" in part or "$(" in part:
            raise SecurityError(tr(lang, "security_substitution_forbidden"))

    return base


class CommandExecutor:
    """Безопасно выполняет команды через Platform Layer."""

    def __init__(
        self,
        timeout: float = DEFAULT_TIMEOUT,
        max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
        lang: str = "ru",
    ):
        self._platform = _PLATFORM
        self.timeout = timeout
        self.max_output_chars = max_output_chars
        self.lang = lang

    async def run(
        self,
        cmdline: str,
        cwd: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> CommandResult:
        base = _validate_command(cmdline, lang=self.lang)
        parts = shlex.split(cmdline, posix=False)
        return await self.run_list(parts, cwd=cwd, timeout=timeout)

    async def run_list(
        self,
        parts: list[str],
        cwd: Optional[str] = None,
        timeout: Optional[float] = None,
        lang: str | None = None,
    ) -> CommandResult:
        """Run pre-split command (bypasses shlex parsing)."""
        _lang = lang or self.lang
        if not parts:
            raise SecurityError(tr(_lang, "security_empty_command"))
        base = parts[0].lower()
        if base in BLACK_LIST:
            raise SecurityError(tr(_lang, "security_blacklisted", base=base))
        if base not in WHITE_LIST:
            raise SecurityError(tr(_lang, "security_not_whitelisted", base=base))
        for token in parts:
            if any(c in token for c in ("|", ";", "&", "`", "$")):
                raise SecurityError(tr(_lang, "security_forbidden_symbol", token=token))
        effective_timeout = timeout or self.timeout

        loop = asyncio.get_event_loop()
        start = loop.time()

        try:
            proc = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    lambda: self._platform.run_command(
                        parts,
                        cwd=cwd,
                        capture_output=True,
                        text=True,
                        timeout=effective_timeout,
                    ),
                ),
                timeout=effective_timeout + 5.0,
            )
            duration = loop.time() - start
            stdout = (proc.stdout or "")[:self.max_output_chars]
            stderr = (proc.stderr or "")[:self.max_output_chars]
            return CommandResult(
                stdout=stdout,
                stderr=stderr,
                exit_code=proc.returncode,
                duration=duration,
            )
        except asyncio.TimeoutError:
            duration = loop.time() - start
            logger.warning("Timeout waiting for command after %.1fs", duration)
            return CommandResult(
                stderr=f"Timeout ({effective_timeout}s)",
                exit_code=-1,
                timed_out=True,
                duration=duration,
            )
        except SecurityError:
            raise
        except subprocess.TimeoutExpired:
            duration = loop.time() - start
            logger.warning("Command timed out (subprocess) after %.1fs", duration)
            return CommandResult(
                stderr=f"Timeout ({effective_timeout}s)",
                exit_code=-1,
                timed_out=True,
                duration=duration,
            )
        except Exception as e:
            duration = loop.time() - start
            logger.exception("Command failed")
            return CommandResult(
                stderr=str(e),
                exit_code=1,
                duration=duration,
            )
