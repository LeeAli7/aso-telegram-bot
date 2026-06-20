"""PTY-терминал (Unix) / Subprocess (Windows) — интерактивные процессы."""
import os
import re
import json
import time
import struct
import subprocess
import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path

from core.platform.factory import get_platform
from config import WORKSPACES_DIR
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from services.translations import tr

_PLATFORM = get_platform()
_PLATFORM_NAME = _PLATFORM.name
PTY_AVAILABLE = _PLATFORM_NAME in ("linux", "termux", "darwin")

if PTY_AVAILABLE:
    import pty
    import tty
    import fcntl
    import termios
    import signal

logger = logging.getLogger(__name__)

_PTY_PID_FILE = os.path.join(WORKSPACES_DIR, ".pty_pids.json")

_ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07|\x1b[>=]|\([AB0-9]')


def _strip_ansi(text: str) -> str:
    """Убирает ANSI escape-последовательности из PTY-вывода."""
    return _ANSI_RE.sub('', text)


@dataclass
class PTYSession:
    """Состояние одной PTY-сессии (Unix)."""
    process: subprocess.Popen
    master_fd: int
    slave_fd: int
    user_id: int
    chat_id: int
    status_msg_id: int | None = None
    output_buf: str = ""
    finished: bool = False
    exit_code: int | None = None
    interactive: bool = False
    start_time: float = 0.0
    label: str = ""


@dataclass
class WinProcessSession:
    """Состояние Windows-субпроцесса (pipes, без PTY)."""
    process: subprocess.Popen
    user_id: int
    chat_id: int
    status_msg_id: int | None = None
    output_buf: str = ""
    finished: bool = False
    exit_code: int | None = None
    interactive: bool = False
    start_time: float = 0.0
    label: str = ""


_pty_sessions: dict[int, PTYSession] = {}
_win_sessions: dict[int, WinProcessSession] = {}


def _get_session(user_id: int) -> PTYSession | WinProcessSession | None:
    """Возвращает активную сессию (PTY или Win)."""
    if user_id in _pty_sessions:
        return _pty_sessions[user_id]
    return _win_sessions.get(user_id)


def _read_pid_file() -> dict[str, list[int]]:
    try:
        with open(_PTY_PID_FILE) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _write_pid_file(data: dict[str, list[int]]):
    with open(_PTY_PID_FILE, "w") as f:
        json.dump(data, f)


def cleanup_orphans():
    """Kill any orphaned PTY processes from a previous bot run."""
    if not PTY_AVAILABLE:
        # Windows: cleanup orphaned PIDs from file
        pids = _read_pid_file()
        for key, pid_list in pids.items():
            for pid in pid_list:
                try:
                    subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                                   capture_output=True, timeout=5)
                except Exception:
                    pass
        _write_pid_file({})
        return
    pids = _read_pid_file()
    total = 0
    for key, pid_list in pids.items():
        for pid in pid_list:
            try:
                os.killpg(os.getpgid(pid), signal.SIGKILL)
                total += 1
            except (ProcessLookupError, OSError):
                pass
    if total:
        logger.info(f"Cleaned up {total} orphaned PTY processes")
    _write_pid_file({})


def _make_nonblocking(fd: int):
    """Делает fd неблокирующим."""
    if not PTY_AVAILABLE:
        return
    flags = fcntl.fcntl(fd, fcntl.F_GETFL)
    fcntl.fcntl(fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)


def _set_pty_size(fd: int, rows: int = 40, cols: int = 120):
    """Устанавливает размер терминала."""
    if not PTY_AVAILABLE:
        return
    try:
        winsize = struct.pack("HHHH", rows, cols, 0, 0)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)
    except OSError:
        pass


def start_pty(user_id: int, chat_id: int, cmd: list[str], cwd: str, label: str = "") -> PTYSession | WinProcessSession:
    """
    Запускает процесс: на Unix через PTY, на Windows через subprocess с pipes.
    Возвращает сессию (PTYSession или WinProcessSession).
    """
    kill_pty(user_id)

    if PTY_AVAILABLE:
        master_fd, slave_fd = os.openpty()
        _set_pty_size(slave_fd)

        proc = subprocess.Popen(
            cmd,
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            cwd=cwd,
            preexec_fn=os.setsid,
            close_fds=True,
        )
        os.close(slave_fd)
        _make_nonblocking(master_fd)

        session: PTYSession = PTYSession(
            process=proc,
            master_fd=master_fd,
            slave_fd=-1,
            user_id=user_id,
            chat_id=chat_id,
            start_time=asyncio.get_event_loop().time(),
            label=label or _format_label(cmd),
        )
        _pty_sessions[user_id] = session
    else:
        # Windows: subprocess with pipes
        creation_flags = 0
        startupinfo = None
        try:
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        except AttributeError:
            pass

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=cwd,
            creationflags=creation_flags,
            startupinfo=startupinfo,
        )

        session = WinProcessSession(
            process=proc,
            user_id=user_id,
            chat_id=chat_id,
            start_time=time.time(),
            label=label or _format_label(cmd),
        )
        _win_sessions[user_id] = session

    # Save PID to file for orphan cleanup
    pids = _read_pid_file()
    key = str(user_id)
    pids.setdefault(key, []).append(proc.pid)
    _write_pid_file(pids)

    return session


def _format_label(cmd: list[str]) -> str:
    if len(cmd) > 2 and cmd[:2] == ["bash", "-c"]:
        return " ".join(cmd[2:])
    return " ".join(cmd)


def get_pty_session(user_id: int) -> PTYSession | WinProcessSession | None:
    return _get_session(user_id)


def list_active_pty() -> list:
    """Возвращает список активных сессий."""
    result = []
    for s in _pty_sessions.values():
        if not s.finished:
            result.append(s)
    for s in _win_sessions.values():
        if not s.finished:
            result.append(s)
    return result


def write_pty(user_id: int, data: str) -> bool:
    """Пишет данные в stdin процесса."""
    session = _get_session(user_id)
    if not session or session.finished:
        return False
    try:
        if isinstance(session, PTYSession) and PTY_AVAILABLE:
            os.write(session.master_fd, data.encode())
        elif isinstance(session, WinProcessSession):
            if session.process.stdin:
                session.process.stdin.write(data.encode())
                session.process.stdin.flush()
        return True
    except (OSError, BrokenPipeError, ValueError):
        return False


def kill_pty(user_id: int):
    """Убивает процесс пользователя."""
    pty_sess = _pty_sessions.pop(user_id, None)
    win_sess = _win_sessions.pop(user_id, None)
    session = pty_sess or win_sess
    if not session:
        return

    if isinstance(session, PTYSession) and PTY_AVAILABLE:
        try:
            if session.process.poll() is None:
                os.killpg(os.getpgid(session.process.pid), signal.SIGTERM)
                try:
                    session.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(os.getpgid(session.process.pid), signal.SIGKILL)
                    session.process.wait()
        except (ProcessLookupError, OSError):
            pass
        try:
            os.close(session.master_fd)
        except OSError:
            pass
    else:
        # Windows kill
        try:
            if session.process.poll() is None:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(session.process.pid)],
                               capture_output=True, timeout=5)
                session.process.wait(timeout=3)
        except Exception:
            session.process.kill()
            session.process.wait(timeout=3)

    session.finished = True

    pids = _read_pid_file()
    key = str(user_id)
    pids.pop(key, None)
    _write_pid_file(pids)


def signal_pty(user_id: int, sig: int):
    """Отправляет сигнал процессу (Unix only)."""
    if not PTY_AVAILABLE:
        return
    session = _pty_sessions.get(user_id)
    if not session or session.finished:
        return
    try:
        os.killpg(os.getpgid(session.process.pid), sig)
    except (ProcessLookupError, OSError):
        pass


async def read_pty(user_id: int, max_read: int = 4096) -> str:
    """Асинхронно читает данные из процесса. Возвращает '' если нечего читать."""
    session = _get_session(user_id)
    if not session or session.finished:
        return ""

    if isinstance(session, PTYSession) and PTY_AVAILABLE:
        loop = asyncio.get_event_loop()
        try:
            data = await loop.run_in_executor(None, lambda: os.read(session.master_fd, max_read))
            decoded = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
            return _strip_ansi(decoded)
        except (BlockingIOError, OSError):
            return ""
    elif isinstance(session, WinProcessSession):
        loop = asyncio.get_event_loop()
        try:
            data = await loop.run_in_executor(
                None,
                lambda: session.process.stdout.read1(max_read) if session.process.stdout else b""
            )
            if not data:
                return ""
            decoded = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
            return _strip_ansi(decoded)
        except (ValueError, OSError, AttributeError):
            return ""
    return ""


async def _retry_edit(msg, text, parse_mode="HTML", reply_markup=None, max_retries=3):
    """edit_text с retry при флуд-контроле."""
    from aiogram.exceptions import TelegramRetryAfter, TelegramBadRequest
    for attempt in range(max_retries):
        try:
            await msg.edit_text(text, parse_mode=parse_mode, reply_markup=reply_markup)
            return True
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 0.5)
        except TelegramBadRequest:
            return False
    return False


async def stream_pty(message, user_id: int, label: str = "▶️", lang: str = "ru"):
    """
    Стримит вывод процесса в сообщение Telegram.
    Обновляет статус-мессадж в реальном времени с кнопкой ⏹ Остановить.
    Завершается когда процесс умер или остановлен.
    """
    try:
        await _stream_pty_impl(message, user_id, label, lang)
    except Exception:
        logger.exception("stream_pty crashed for user %d", user_id)
        try:
            session = _get_session(user_id)
            if session and session.status_msg_id:
                from aiogram.exceptions import TelegramBadRequest
                try:
                    await message.bot.edit_message_text(
                        tr(lang, "vibe_process_launch_error"), message.chat.id, session.status_msg_id
                    )
                except TelegramBadRequest:
                    await message.answer(tr(lang, "vibe_process_launch_error"))
        except Exception:
            pass
        kill_pty(user_id)


async def _stream_pty_impl(message, user_id: int, label: str, lang: str = "ru"):
    session = _get_session(user_id)
    if not session:
        await message.answer(tr(lang, "vibe_no_process"))
        return

    import html as _html
    from aiogram.exceptions import TelegramRetryAfter, TelegramBadRequest

    stop_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏹ " + tr(lang, "vibe_stop"), callback_data="vibe_stop_process")],
        ]
    )

    status_msg = await message.answer(
        f"{label} <i>{tr(lang, 'vibe_running_label')}</i>", parse_mode="HTML",
        reply_markup=stop_kb,
    )
    session.status_msg_id = status_msg.message_id

    UPDATE_INTERVAL = 1.0
    HEARTBEAT_INTERVAL = 120.0
    TIMEOUT_INTERVAL = 300.0
    last_update = asyncio.get_event_loop().time()
    last_output_time = asyncio.get_event_loop().time()
    MAX_OUTPUT = 3800
    last_text = ""
    timeout_warned = False

    def _esc(text: str) -> str:
        """Экранирует HTML + ограничивает длину."""
        return _html.escape(text)[:MAX_OUTPUT]

    while True:
        data = await read_pty(user_id)
        if data:
            session.output_buf += data
            last_output_time = asyncio.get_event_loop().time()
            timeout_warned = False

        poll = session.process.poll()
        if poll is not None:
            # Drain remaining output
            try:
                while True:
                    chunk = await read_pty(user_id, 65536)
                    if not chunk:
                        break
                    session.output_buf += chunk
            except Exception:
                pass
            session.finished = True
            session.exit_code = poll

            # Remove from session dicts
            _pty_sessions.pop(user_id, None)
            _win_sessions.pop(user_id, None)

            # Close handles
            if isinstance(session, PTYSession):
                try:
                    os.close(session.master_fd)
                except OSError:
                    pass

            pids = _read_pid_file()
            pids.pop(str(user_id), None)
            _write_pid_file(pids)

            display = _esc(session.output_buf.strip() or tr(lang, "vibe_empty_output"))
            if len(display) > MAX_OUTPUT:
                display = display[:MAX_OUTPUT - 50] + "\n..."

            if poll == 0:
                header = tr(lang, "vibe_process_done", code=poll)
            else:
                header = tr(lang, "vibe_process_error", code=poll)

            await _retry_edit(status_msg, f"{header}\n<pre>{display}</pre>")
            return

        now = asyncio.get_event_loop().time()
        elapsed = now - session.start_time

        if not session.output_buf:
            idle = now - last_output_time
            if idle > TIMEOUT_INTERVAL and not timeout_warned:
                try:
                    await status_msg.edit_text(
                        f"{label}\n<i>{tr(lang, 'vibe_timeout_warning', secs=int(elapsed))}</i>\n"
                        f"{tr(lang, 'vibe_stop_hint_short')}",
                        parse_mode="HTML", reply_markup=stop_kb,
                    )
                    timeout_warned = True
                except Exception:
                    pass
            elif idle > HEARTBEAT_INTERVAL and not timeout_warned:
                try:
                    await status_msg.edit_text(
                        f"{label} <i>{tr(lang, 'vibe_running_heartbeat', secs=int(elapsed))}</i>",
                        parse_mode="HTML", reply_markup=stop_kb,
                    )
                except Exception:
                    pass

        if now - last_update >= UPDATE_INTERVAL and session.output_buf:
            display = _esc(session.output_buf)
            if len(display) > MAX_OUTPUT:
                display = "..." + display[-(MAX_OUTPUT - 50):]
            if display != last_text:
                ok = await _retry_edit(status_msg, f"{label}\n<pre>{display}</pre>", reply_markup=stop_kb)
                if ok:
                    last_text = display
            last_update = now

        await asyncio.sleep(0.1)
