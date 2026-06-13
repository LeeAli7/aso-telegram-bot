"""Архивация проектов (zip)."""
import os
import zipfile
import tempfile
from pathlib import Path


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
            target = (root / member).resolve()
            if not str(target).startswith(str(root.resolve())):
                continue
            zf.extract(member, root)
            if not member.endswith('/'):
                extracted.append(member)

    return extracted
