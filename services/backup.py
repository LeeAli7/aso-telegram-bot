"""Бэкапы workspace и базы данных."""
import os
import shutil
import time
import logging
from pathlib import Path
from config import WORKSPACES_DIR, DATABASE_PATH

logger = logging.getLogger(__name__)


def backup_workspaces(backup_dir: str | None = None) -> str:
    """Создаёт zip-архив всех workspace в backup_dir."""
    if backup_dir is None:
        backup_dir = os.path.join(os.path.dirname(WORKSPACES_DIR), "backups")
    os.makedirs(backup_dir, exist_ok=True)

    timestamp = time.strftime("%Y%m%d_%H%M%S")
    archive_name = os.path.join(backup_dir, f"workspaces_{timestamp}")

    if not os.path.isdir(WORKSPACES_DIR):
        logger.warning("Workspaces dir %s not found, skipping", WORKSPACES_DIR)
        return ""

    archive_path = shutil.make_archive(archive_name, "zip", WORKSPACES_DIR)
    logger.info("Workspaces backup created: %s", archive_path)
    return archive_path


def backup_database(backup_dir: str | None = None) -> str:
    """Копирует файл базы данных в backup_dir."""
    if backup_dir is None:
        backup_dir = os.path.join(os.path.dirname(WORKSPACES_DIR), "backups")
    os.makedirs(backup_dir, exist_ok=True)

    if not os.path.isfile(DATABASE_PATH):
        logger.warning("Database %s not found, skipping", DATABASE_PATH)
        return ""

    timestamp = time.strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(backup_dir, f"bot_{timestamp}.db")
    shutil.copy2(DATABASE_PATH, backup_path)
    logger.info("Database backup created: %s", backup_path)
    return backup_path


def cleanup_old_backups(backup_dir: str, keep_days: int = 7):
    """Удаляет бэкапы старше keep_days дней."""
    if not os.path.isdir(backup_dir):
        return
    cutoff = time.time() - (keep_days * 86400)
    removed = 0
    for fname in os.listdir(backup_dir):
        fpath = os.path.join(backup_dir, fname)
        if os.path.isfile(fpath) and os.path.getmtime(fpath) < cutoff:
            os.unlink(fpath)
            removed += 1
    if removed:
        logger.info("Cleaned up %d old backups from %s", removed, backup_dir)


def run_backup(backup_dir: str | None = None) -> dict[str, str]:
    """Запускает полный бэкап: workspace + БД."""
    result = {}
    try:
        ws = backup_workspaces(backup_dir)
        if ws:
            result["workspaces"] = ws
    except Exception as e:
        logger.exception("Workspace backup failed")
        result["workspaces_error"] = str(e)

    try:
        db = backup_database(backup_dir)
        if db:
            result["database"] = db
    except Exception as e:
        logger.exception("Database backup failed")
        result["database_error"] = str(e)

    try:
        cleanup_old_backups(backup_dir or os.path.join(os.path.dirname(WORKSPACES_DIR), "backups"))
    except Exception as e:
        logger.warning("Backup cleanup failed: %s", e)

    return result
