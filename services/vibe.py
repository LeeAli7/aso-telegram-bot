"""
Сервис для вайбкодинга:
- Управление рабочими пространствами (workspace/)
- Парсинг ответа AI и запись файлов
- Генерация дерева проекта
- Архивация проекта
- PTY-терминал (интерактивные процессы)
"""

import os
import re
import json
import zipfile
import tempfile
import shutil
import struct
import subprocess
import asyncio
import logging
from pathlib import Path

try:
    import pty
    import tty
    import fcntl
    import termios
    import signal
    PTY_AVAILABLE = True
except ImportError:
    PTY_AVAILABLE = False
from dataclasses import dataclass, field
from config import WORKSPACES_DIR
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

logger = logging.getLogger(__name__)

_PTY_PID_FILE = os.path.join(WORKSPACES_DIR, ".pty_pids.json")


def get_user_workspace(user_id: int) -> Path:
    """Возвращает путь к папке пользователя, создаёт если нет."""
    path = Path(WORKSPACES_DIR) / str(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_project_path(user_id: int, project_name: str) -> Path:
    """Возвращает путь к папке проекта."""
    safe_name = re.sub(r'[^\w\-]', '_', project_name)
    return get_user_workspace(user_id) / safe_name


def create_project_dir(user_id: int, project_name: str) -> Path:
    """Создаёт папку проекта и возвращает путь."""
    path = get_project_path(user_id, project_name)
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_project_tree(project_path: str, max_depth: int = 4) -> str:
    """Генерирует дерево файлов проекта."""
    root = Path(project_path)
    if not root.exists():
        return "(пустой проект)"

    lines = []

    def _walk(path: Path, prefix: str = "", depth: int = 0):
        if depth > max_depth:
            return
        try:
            entries = sorted(path.iterdir(), key=lambda e: (e.is_file(), e.name))
        except PermissionError:
            return

        for i, entry in enumerate(entries):
            is_last = (i == len(entries) - 1)
            connector = "└── " if is_last else "├── "
            lines.append(f"{prefix}{connector}{entry.name}")
            if entry.is_dir():
                extension = "    " if is_last else "│   "
                _walk(entry, prefix + extension, depth + 1)

    lines.append(root.name + "/")
    _walk(root)
    return "\n".join(lines)


def read_project_files(project_path: str, max_chars: int = 16000) -> str:
    """Читает ключевые файлы проекта для контекста AI."""
    root = Path(project_path)
    if not root.exists():
        return ""

    CODE_EXTS = {'.py', '.js', '.ts', '.jsx', '.tsx', '.html', '.css',
                 '.json', '.yaml', '.yml', '.toml', '.md', '.txt', '.sh',
                 '.go', '.rs', '.java', '.c', '.cpp', '.h', '.ini', '.cfg',
                 '.env.example', '.sql', '.xml', '.php', '.rb', '.swift'}

    collected = []
    total = 0

    for fpath in sorted(root.rglob("*")):
        if not fpath.is_file():
            continue
        if fpath.suffix not in CODE_EXTS:
            continue
        parts = fpath.relative_to(root).parts
        if any(p.startswith('.') or p in ('__pycache__', 'node_modules', '.git') for p in parts):
            continue

        try:
            content = fpath.read_text(encoding='utf-8', errors='replace')
        except Exception:
            continue

        rel = fpath.relative_to(root)
        snippet = f"### {rel}\n```\n{content}\n```\n"

        if total + len(snippet) > max_chars:
            remaining = max_chars - total
            if remaining > 200:
                collected.append(f"### {rel}\n```\n{content[:remaining]}...\n```\n")
            break

        collected.append(snippet)
        total += len(snippet)

    return "\n".join(collected)


def list_all_files(project_path: str) -> str:
    """Возвращает полный список ВСЕХ файлов проекта (только пути, без содержимого)."""
    root = Path(project_path)
    if not root.exists():
        return "(пусто)"

    files = []
    for fpath in sorted(root.rglob("*")):
        if not fpath.is_file():
            continue
        parts = fpath.relative_to(root).parts
        if any(p.startswith('.') or p in ('__pycache__', 'node_modules', '.git') for p in parts):
            continue
        files.append(str(fpath.relative_to(root)))

    if not files:
        return "(пусто — нет файлов)"

    return "\n".join(f"  • {f}" for f in files)


def delete_file(project_path: str, relative_path: str) -> bool:
    """Удаляет файл из проекта. Возвращает True если успешно."""
    root = Path(project_path).resolve()
    target = (root / relative_path).resolve()

    if not str(target).startswith(str(root)):
        return False
    if not target.is_file():
        return False

    target.unlink()
    # Удаляем пустые родительские папки (кроме корня)
    try:
        for parent in target.parents:
            if parent == root or parent.parent == root:
                break
            if not any(parent.iterdir()):
                parent.rmdir()
    except OSError:
        pass
    return True


# ──────────────────────────────────────
# Парсинг ответа AI → файлы
# ──────────────────────────────────────

# Формат блока файла в ответе AI:
# ```путь/к/файлу.py
# ...код...
# ```
FILE_BLOCK_PATTERN = re.compile(
    r'```([^\n`]+)\n([\s\S]*?)```',
    re.MULTILINE
)


def looks_like_path(lang_hint: str) -> bool:
    """Проверяет, является ли подсказка путём к файлу, а не языком."""
    hint = lang_hint.strip()
    # Путь содержит / или . с расширением
    return '/' in hint or (
        '.' in hint and
        not hint.lower() in {
            'python', 'javascript', 'typescript', 'js', 'ts',
            'html', 'css', 'bash', 'sh', 'json', 'yaml', 'toml',
            'rust', 'go', 'java', 'c', 'cpp', 'plaintext', 'text',
            'markdown', 'md', 'sql', 'xml', 'php', 'ruby', 'rb',
        }
    )


def parse_ai_response(response: str, project_path: str) -> tuple[str, list[str]]:
    """
    Парсит ответ AI.
    Возвращает (текст_для_пользователя, список_созданных_файлов).
    Файлы с путями автоматически записываются в project_path.
    Блоки DELETE path удаляют файлы.
    """
    root = Path(project_path).resolve()
    created_files = []
    text_parts = []
    last_end = 0

    for match in FILE_BLOCK_PATTERN.finditer(response):
        start, end = match.span()
        lang_hint = match.group(1).strip()
        code = match.group(2)

        # Текст до блока
        if start > last_end:
            text_parts.append(response[last_end:start].strip())

        # ── DELETE-блок ──
        if lang_hint.upper().startswith("DELETE"):
            parts = lang_hint.split(None, 1)
            if len(parts) >= 2:
                file_to_delete = parts[1].strip()
                if delete_file(str(root), file_to_delete):
                    created_files.append(f"[удалён] {file_to_delete}")
                    text_parts.append(f"🗑 <code>{file_to_delete}</code> — удалён")
                else:
                    text_parts.append(f"⚠️ Не удалось удалить <code>{file_to_delete}</code>: файл не найден")
            else:
                text_parts.append(f"```{lang_hint}\n{code}```")
            last_end = end
            continue

        if looks_like_path(lang_hint):
            # Это файл — записываем (создаёт или перезаписывает)
            file_path = (root / lang_hint.lstrip('/')).resolve()
            if not str(file_path).startswith(str(root)):
                text_parts.append(f"⚠️ <code>{lang_hint}</code> — путь вне проекта, сохранение запрещено")
                last_end = end
                continue
            file_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                file_path.write_text(code, encoding='utf-8')
                created_files.append(lang_hint)
                text_parts.append(f"📄 <code>{lang_hint}</code> — сохранён")
            except Exception as e:
                text_parts.append(f"⚠️ Не удалось сохранить <code>{lang_hint}</code>: {e}")
        else:
            # Обычный блок кода — оставляем как есть
            text_parts.append(f"```{lang_hint}\n{code}```")

        last_end = end

    # Хвост текста
    if last_end < len(response):
        text_parts.append(response[last_end:].strip())

    final_text = "\n\n".join(p for p in text_parts if p)
    return final_text, created_files


# ──────────────────────────────────────
# Архивация
# ──────────────────────────────────────

def zip_project(project_path: str, project_name: str) -> str:
    """
    Создаёт zip-архив проекта во временной папке.
    Возвращает путь к zip-файлу.
    """
    tmp_dir = tempfile.mkdtemp()
    zip_path = os.path.join(tmp_dir, f"{project_name}.zip")

    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        root = Path(project_path)
        for fpath in root.rglob("*"):
            if not fpath.is_file():
                continue
            arcname = os.path.join(project_name, str(fpath.relative_to(root)))
            zf.write(fpath, arcname)

    return zip_path


def unzip_to_project(zip_path: str, project_path: str) -> list[str]:
    """
    Распаковывает zip в папку проекта.
    Возвращает список распакованных файлов.
    """
    root = Path(project_path)
    root.mkdir(parents=True, exist_ok=True)
    extracted = []

    with zipfile.ZipFile(zip_path, 'r') as zf:
        for member in zf.namelist():
            # Защита от path traversal
            target = (root / member).resolve()
            if not str(target).startswith(str(root.resolve())):
                continue
            zf.extract(member, root)
            if not member.endswith('/'):
                extracted.append(member)

    return extracted


# ════════════════════════════════════════════════════════════════
# PTY-терминал — интерактивные процессы
# ════════════════════════════════════════════════════════════════

_ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07|\x1b[>=]|\([AB0-9]')


def _strip_ansi(text: str) -> str:
    """Убирает ANSI escape-последовательности из PTY-вывода."""
    return _ANSI_RE.sub('', text)

@dataclass
class PTYSession:
    """Состояние одной PTY-сессии."""
    process: subprocess.Popen
    master_fd: int
    slave_fd: int
    user_id: int
    chat_id: int
    status_msg_id: int | None = None
    output_buf: str = ""
    finished: bool = False
    exit_code: int | None = None
    interactive: bool = False  # True = ждём ввода от пользователя
    start_time: float = 0.0
    label: str = ""  # человекочитаемая команда для /ps


# user_id → PTYSession
_pty_sessions: dict[int, PTYSession] = {}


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


def start_pty(user_id: int, chat_id: int, cmd: list[str], cwd: str, label: str = "") -> PTYSession:
    """Запускает процесс в PTY и возвращает сессию."""
    if not PTY_AVAILABLE:
        raise RuntimeError("PTY is not available on this platform")
    # Убиваем старую сессию если есть
    kill_pty(user_id)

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

    session = PTYSession(
        process=proc,
        master_fd=master_fd,
        slave_fd=-1,  # уже закрыт
        user_id=user_id,
        chat_id=chat_id,
        start_time=asyncio.get_event_loop().time(),
        label=label or " ".join(cmd[2:]) if len(cmd) > 2 and cmd[:2] == ["bash", "-c"] else " ".join(cmd),
    )
    _pty_sessions[user_id] = session

    # Persist PID for orphan cleanup on restart
    pids = _read_pid_file()
    key = str(user_id)
    pids.setdefault(key, []).append(proc.pid)
    _write_pid_file(pids)

    return session


def get_pty_session(user_id: int) -> PTYSession | None:
    return _pty_sessions.get(user_id)


def list_active_pty() -> list[PTYSession]:
    """Возвращает список активных PTY-сессий."""
    return [s for s in _pty_sessions.values() if not s.finished]


def write_pty(user_id: int, data: str) -> bool:
    """Пишет данные в stdin PTY-процесса."""
    session = _pty_sessions.get(user_id)
    if not session or session.finished:
        return False
    try:
        os.write(session.master_fd, data.encode())
        return True
    except (OSError, BrokenPipeError):
        return False


def kill_pty(user_id: int):
    """Убивает PTY-процесс пользователя."""
    if not PTY_AVAILABLE:
        return
    session = _pty_sessions.pop(user_id, None)
    if not session:
        return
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
    session.finished = True

    # Remove PID from persistence file
    pids = _read_pid_file()
    key = str(user_id)
    pids.pop(key, None)
    _write_pid_file(pids)


def signal_pty(user_id: int, sig: int):
    """Отправляет сигнал PTY-процессу."""
    session = _pty_sessions.get(user_id)
    if not session or session.finished:
        return
    try:
        os.killpg(os.getpgid(session.process.pid), sig)
    except (ProcessLookupError, OSError):
        pass


async def read_pty(user_id: int, max_read: int = 4096) -> str:
    """Асинхронно читает данные из PTY. Возвращает '' если нечего читать."""
    session = _pty_sessions.get(user_id)
    if not session or session.finished:
        return ""
    loop = asyncio.get_event_loop()
    try:
        data = await loop.run_in_executor(None, lambda: os.read(session.master_fd, max_read))
        decoded = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        return _strip_ansi(decoded)
    except (BlockingIOError, OSError):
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


async def stream_pty(message, user_id: int, label: str = "▶️"):
    """
    Стримит вывод PTY-процесса в сообщение Telegram.
    Обновляет статус-мессадж в реальном времени с кнопкой ⏹ Остановить.
    Завершается когда процесс умер или остановлен.
    """
    try:
        await _stream_pty_impl(message, user_id, label)
    except Exception:
        logger.exception("stream_pty crashed for user %d", user_id)
        try:
            session = _pty_sessions.get(user_id)
            if session and session.status_msg_id:
                from aiogram.exceptions import TelegramBadRequest
                try:
                    await message.bot.edit_message_text(
                        "⚠️ Ошибка при запуске процесса.", message.chat.id, session.status_msg_id
                    )
                except TelegramBadRequest:
                    await message.answer("⚠️ Ошибка при запуске процесса.")
        except Exception:
            pass
        kill_pty(user_id)


async def _stream_pty_impl(message, user_id: int, label: str):
    session = _pty_sessions.get(user_id)
    if not session:
        await message.answer("⚠️ Нет активного процесса.")
        return

    from handlers.chat import _escape_html
    from aiogram.exceptions import TelegramRetryAfter, TelegramBadRequest

    stop_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏹ Остановить", callback_data="vibe_stop_process")],
        ]
    )

    status_msg = await message.answer(
        f"{label} <i>Запускаю...</i>", parse_mode="HTML",
        reply_markup=stop_kb,
    )
    session.status_msg_id = status_msg.message_id

    UPDATE_INTERVAL = 1.0
    HEARTBEAT_INTERVAL = 120.0  # сек без вывода — показать статус
    TIMEOUT_INTERVAL = 300.0     # сек без вывода — предложить остановить
    last_update = asyncio.get_event_loop().time()
    last_output_time = asyncio.get_event_loop().time()
    MAX_OUTPUT = 3800
    last_text = ""
    timeout_warned = False

    while True:
        # Читаем доступные данные
        data = await read_pty(user_id)
        if data:
            session.output_buf += data
            last_output_time = asyncio.get_event_loop().time()
            timeout_warned = False

        # Проверяем жив ли процесс
        poll = session.process.poll()
        if poll is not None:
            # Процесс завершился — добиваем остатки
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
            _pty_sessions.pop(user_id, None)
            try:
                os.close(session.master_fd)
            except OSError:
                pass
            pids = _read_pid_file()
            pids.pop(str(user_id), None)
            _write_pid_file(pids)

            # Финальное сообщение — показываем НАЧАЛО вывода (там traceback)
            display = session.output_buf.strip() or "(нет вывода)"
            if len(display) > MAX_OUTPUT:
                display = display[:MAX_OUTPUT - 50] + "\n... (обрезано)"

            if poll == 0:
                header = f"✅ Выполнено (код 0)"
            else:
                header = f"❌ Завершено с ошибкой (код {poll})"

            await _retry_edit(status_msg, f"{header}\n<pre>{display}</pre>")
            return

        # Живой процесс — обновляем сообщение
        now = asyncio.get_event_loop().time()
        elapsed = now - session.start_time

        # Heartbeat / timeout check
        if not session.output_buf:
            idle = now - last_output_time
            if idle > TIMEOUT_INTERVAL and not timeout_warned:
                try:
                    await status_msg.edit_text(
                        f"{label}\n<i>Процесс выполняется более {int(elapsed)} сек без вывода.</i>\n"
                        "Нажми ⏹ Остановить чтобы прервать.",
                        parse_mode="HTML", reply_markup=stop_kb,
                    )
                    timeout_warned = True
                except Exception:
                    pass
            elif idle > HEARTBEAT_INTERVAL and not timeout_warned:
                try:
                    await status_msg.edit_text(
                        f"{label} <i>Выполняется... ({int(elapsed)} сек)</i>",
                        parse_mode="HTML", reply_markup=stop_kb,
                    )
                except Exception:
                    pass

        if now - last_update >= UPDATE_INTERVAL and session.output_buf:
            display = session.output_buf
            if len(display) > MAX_OUTPUT:
                # Показываем КОНЕЦ вывода (tail) для живых процессов
                display = "..." + display[-(MAX_OUTPUT - 50):]
            if display != last_text:
                ok = await _retry_edit(status_msg, f"{label}\n<pre>{display}</pre>", reply_markup=stop_kb)
                if ok:
                    last_text = display
            last_update = now

        await asyncio.sleep(0.1)
