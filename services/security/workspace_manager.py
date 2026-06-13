"""Изолированное управление файлами внутри рабочего пространства."""
import os
import re
import shutil
from pathlib import Path
from typing import Optional

from config import WORKSPACES_DIR


class SecurityError(Exception):
    """Попытка выхода за пределы рабочего пространства."""


class WorkspaceIsolationError(SecurityError):
    """Файл находится вне разрешённой директории."""


def _validate_path(root: Path, target: Path) -> Path:
    """Проверяет что target находится внутри root. Возвращает нормализованный путь."""
    resolved_root = root.resolve()
    resolved_target = target.resolve()
    if not str(resolved_target).startswith(str(resolved_root)):
        raise WorkspaceIsolationError(
            f"Path traversal blocked: {target} is outside {root}"
        )
    return resolved_target


class WorkspaceManager:
    """Безопасный доступ к файлам проекта через workspace."""

    BASE_DIR: Path = Path(WORKSPACES_DIR)

    @classmethod
    def _ensure_base(cls):
        cls.BASE_DIR.mkdir(parents=True, exist_ok=True)

    @classmethod
    def user_dir(cls, user_id: int) -> Path:
        """Возвращает и создаёт папку пользователя."""
        path = cls.BASE_DIR / str(user_id)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @classmethod
    def project_dir(cls, user_id: int, project_name: str) -> Path:
        """Возвращает путь к папке проекта (создаёт при необходимости)."""
        safe_name = re.sub(r'[^\w\-]', '_', project_name)
        path = cls.user_dir(user_id) / safe_name
        path.mkdir(parents=True, exist_ok=True)
        return path

    @classmethod
    def resolve(cls, user_id: int, *parts: str) -> Path:
        """Безопасно резолвит путь внутри workspace пользователя."""
        root = cls.BASE_DIR / str(user_id)
        target = root.joinpath(*parts)
        return _validate_path(root, target)

    # ── Файловые операции ──

    @classmethod
    def read_file(cls, user_id: int, rel_path: str) -> str:
        """Читает файл из workspace пользователя."""
        target = cls.resolve(user_id, rel_path)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {rel_path}")
        try:
            return target.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            raise IOError(f"Failed to read {rel_path}: {e}")

    @classmethod
    def write_file(cls, user_id: int, rel_path: str, content: str) -> Path:
        """Записывает файл в workspace пользователя."""
        target = cls.resolve(user_id, rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            target.write_text(content, encoding="utf-8")
            return target
        except Exception as e:
            raise IOError(f"Failed to write {rel_path}: {e}")

    @classmethod
    def delete_file(cls, user_id: int, rel_path: str) -> bool:
        """Удаляет файл из workspace пользователя."""
        target = cls.resolve(user_id, rel_path)
        if not target.is_file():
            return False
        target.unlink()
        cls._cleanup_empty_dirs(target.parent, cls.BASE_DIR / str(user_id))
        return True

    @classmethod
    def move_file(cls, user_id: int, src_rel: str, dst_rel: str) -> Path:
        """Перемещает файл внутри workspace пользователя."""
        src = cls.resolve(user_id, src_rel)
        dst = cls.resolve(user_id, dst_rel)
        if not src.is_file():
            raise FileNotFoundError(f"Source not found: {src_rel}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        cls._cleanup_empty_dirs(src.parent, cls.BASE_DIR / str(user_id))
        return dst

    @classmethod
    def copy_file(cls, user_id: int, src_rel: str, dst_rel: str) -> Path:
        """Копирует файл внутри workspace пользователя."""
        src = cls.resolve(user_id, src_rel)
        dst = cls.resolve(user_id, dst_rel)
        if not src.is_file():
            raise FileNotFoundError(f"Source not found: {src_rel}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(src), str(dst))
        return dst

    @classmethod
    def list_files(cls, user_id: int, subdir: str = "", max_depth: int = 99) -> list[Path]:
        """Возвращает список всех файлов внутри поддиректории workspace."""
        root = cls.resolve(user_id, subdir) if subdir else cls.BASE_DIR / str(user_id)
        _validate_path(cls.BASE_DIR / str(user_id), root)
        if not root.is_dir():
            return []
        files = []
        for fpath in sorted(root.rglob("*")):
            if not fpath.is_file():
                continue
            _validate_path(cls.BASE_DIR / str(user_id), fpath)
            files.append(fpath)
        return files

    @classmethod
    def project_tree(cls, user_id: int, project_name: str = "", max_depth: int = 4) -> str:
        """Генерирует дерево файлов проекта."""
        root = cls.project_dir(user_id, project_name) if project_name else cls.user_dir(user_id)
        if not root.exists():
            return "(empty)"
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
                connector = "\u2514\u2500\u2500 " if is_last else "\u251c\u2500\u2500 "
                lines.append(f"{prefix}{connector}{entry.name}")
                if entry.is_dir():
                    extension = "    " if is_last else "\u2502   "
                    _walk(entry, prefix + extension, depth + 1)
        lines.append(root.name + "/")
        _walk(root)
        return "\n".join(lines)

    @classmethod
    def delete_project(cls, user_id: int, project_name: str) -> bool:
        """Удаляет весь проект."""
        root = cls.project_dir(user_id, project_name)
        if not root.exists():
            return False
        shutil.rmtree(str(root), ignore_errors=True)
        return True

    @classmethod
    def _cleanup_empty_dirs(cls, start: Path, stop_at: Path):
        """Подчищает пустые директории от start вверх до stop_at."""
        for parent in start.parents:
            if parent == stop_at or parent.parent == stop_at:
                break
            try:
                if not any(parent.iterdir()):
                    parent.rmdir()
            except OSError:
                pass
