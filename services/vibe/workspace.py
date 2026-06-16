"""Управление рабочими пространствами пользователей.
Использует WorkspaceManager из слоя безопасности."""
import re
from pathlib import Path
from config import WORKSPACES_DIR
from services.security.workspace_manager import WorkspaceManager
from services.translations import tr


def get_user_workspace(user_id: int) -> Path:
    return WorkspaceManager.user_dir(user_id)


def get_project_path(user_id: int, project_name: str) -> Path:
    return WorkspaceManager.project_dir(user_id, project_name)


def create_project_dir(user_id: int, project_name: str) -> Path:
    return WorkspaceManager.project_dir(user_id, project_name)


def get_project_tree(project_path: str, max_depth: int = 4, lang: str = "ru") -> str:
    root = Path(project_path).resolve()
    if not root.exists():
        return tr(lang, "empty_project")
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


def list_all_files(project_path: str, lang: str = "ru") -> str:
    root = Path(project_path)
    if not root.exists():
        return tr(lang, "vibe_empty_output")
    files = []
    for fpath in sorted(root.rglob("*")):
        if not fpath.is_file():
            continue
        parts = fpath.relative_to(root).parts
        if any(p.startswith('.') or p in ('__pycache__', 'node_modules', '.git') for p in parts):
            continue
        files.append(str(fpath.relative_to(root)))
    if not files:
        return tr(lang, "vibe_no_files_yet")
    return "\n".join(f"  • {f}" for f in files)
