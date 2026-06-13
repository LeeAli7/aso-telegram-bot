"""Операции с отдельными файлами внутри проекта.
Использует WorkspaceManager из слоя безопасности."""
from pathlib import Path
from services.security.workspace_manager import WorkspaceManager


def delete_file(project_path: str, relative_path: str) -> bool:
    root = Path(project_path).resolve()
    target = (root / relative_path).resolve()
    if not str(target).startswith(str(root)):
        return False
    if not target.is_file():
        return False
    target.unlink()
    try:
        for parent in target.parents:
            if parent == root or parent.parent == root:
                break
            if not any(parent.iterdir()):
                parent.rmdir()
    except OSError:
        pass
    return True
