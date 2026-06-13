"""Security layer: CommandExecutor + WorkspaceManager."""
from services.security.command_executor import (
    CommandExecutor,
    CommandResult,
    CommandError,
    SecurityError as CmdSecurityError,
    WHITE_LIST,
    BLACK_LIST,
)
from services.security.workspace_manager import (
    WorkspaceManager,
    SecurityError as WsSecurityError,
    WorkspaceIsolationError,
)

SecurityError = CmdSecurityError  # re-export

__all__ = [
    "CommandExecutor",
    "CommandResult",
    "CommandError",
    "SecurityError",
    "WorkspaceManager",
    "WorkspaceIsolationError",
    "WHITE_LIST",
    "BLACK_LIST",
]
