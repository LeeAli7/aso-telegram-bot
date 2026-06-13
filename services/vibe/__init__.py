"""
Сервис для вайбкодинга — модульная архитектура.
Все публичные функции ре-экспортируются для обратной совместимости.
"""

from services.vibe.workspace import (
    get_user_workspace,
    get_project_path,
    create_project_dir,
    get_project_tree,
    read_project_files,
    list_all_files,
)
from services.vibe.files import (
    delete_file,
)
from services.vibe.parser import (
    FILE_BLOCK_PATTERN,
    looks_like_path,
    parse_ai_response,
)
from services.vibe.archive import (
    zip_project,
    unzip_to_project,
)
from services.vibe.terminal import (
    PTY_AVAILABLE,
    PTYSession,
    WinProcessSession,
    _pty_sessions,
    _win_sessions,
    _PTY_PID_FILE,
    _ANSI_RE,
    _strip_ansi,
    _read_pid_file,
    _write_pid_file,
    _make_nonblocking,
    _set_pty_size,
    cleanup_orphans,
    start_pty,
    get_pty_session,
    list_active_pty,
    write_pty,
    kill_pty,
    signal_pty,
    read_pty,
    _retry_edit,
    stream_pty,
)

# ── Экспорт из слоя безопасности ──
from services.security.command_executor import (
    CommandExecutor,
    CommandResult,
    CommandError as CmdError,
    SecurityError as CmdSecurityError,
    WHITE_LIST,
    BLACK_LIST,
)
from services.security.workspace_manager import (
    WorkspaceManager,
    SecurityError as WsSecurityError,
    WorkspaceIsolationError,
)

CommandError = CmdError
SecurityError = CmdSecurityError

__all__ = [
    "get_user_workspace",
    "get_project_path",
    "create_project_dir",
    "get_project_tree",
    "read_project_files",
    "list_all_files",
    "delete_file",
    "FILE_BLOCK_PATTERN",
    "looks_like_path",
    "parse_ai_response",
    "zip_project",
    "unzip_to_project",
    "PTY_AVAILABLE",
    "PTYSession",
    "WinProcessSession",
    "_pty_sessions",
    "_win_sessions",
    "_PTY_PID_FILE",
    "_ANSI_RE",
    "_strip_ansi",
    "_read_pid_file",
    "_write_pid_file",
    "_make_nonblocking",
    "_set_pty_size",
    "cleanup_orphans",
    "start_pty",
    "get_pty_session",
    "list_active_pty",
    "write_pty",
    "kill_pty",
    "signal_pty",
    "read_pty",
    "_retry_edit",
    "stream_pty",
    # Security layer
    "CommandExecutor",
    "CommandResult",
    "CommandError",
    "SecurityError",
    "WorkspaceManager",
    "WorkspaceIsolationError",
    "WHITE_LIST",
    "BLACK_LIST",
]
