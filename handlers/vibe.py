"""
Хендлер вайбкодинга:
- Создание/выбор проектов
- Кодинг-сессия (AI пишет файлы в изолированную папку)
- Скачивание проекта zip-архивом
- Загрузка zip → новый проект
"""

import json
import os
import shutil
import tempfile
import asyncio
import signal
import time
from pathlib import Path
from core.platform import get_shell, get_terminal_cmd, get_python_cmd

from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.types import Message, CallbackQuery, FSInputFile, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete as sql_delete

from database.models import User, Provider, Project, VibeSession
from handlers.common import get_or_create_user, is_reasoning_enabled, is_savereasoning_enabled
from handlers.chat import get_active_provider, markdown_to_html, split_text, stream_and_display, async_send_chunks, _strip_tables
from keyboards.menus import (
    main_menu, vibe_menu, vibe_coding_menu, back_menu,
    projects_list_inline, project_actions_inline,
    confirm_delete_project_inline,
    vibe_files_inline, file_actions_inline, confirm_delete_file_inline,
    vibe_run_inline, vibe_stop_run_inline, terminal_menu, interactive_menu,
    resolve_file_id,
)
from services.vibe import (
    create_project_dir, get_project_tree,
    read_project_files, list_all_files,
    parse_ai_response, zip_project,
    unzip_to_project, get_user_workspace, delete_file,
    start_pty, write_pty, read_pty, kill_pty, stream_pty,
    get_pty_session, list_active_pty,
    PTY_AVAILABLE, CommandExecutor,
)
from services.ai_client import send_message
from services.translations import tr
from states.vibe import CreateProjectFSM, VibeMode, TerminalMode, InteractiveSession

router = Router()

# Системный промпт для вайб-режима
VIBE_SYSTEM_PROMPT = """Ты — опытный программист и архитектор ПО, помогающий пользователю создавать проекты.
Ты имеешь ПОЛНЫЙ КОНТРОЛЬ над файлами проекта: можешь создавать, редактировать и удалять файлы.

 ВАЖНОЕ ПРАВИЛО — библиотеки для Telegram-ботов:
По умолчанию используй ТОЛЬКО aiogram 3.x (в проекте уже установлен aiogram 3.29.0).
Библиотека python-telegram-bot (любой версии 20.x) НЕСОВМЕСТИМА с Python 3.13 — проекты с ней НЕ ЗАПУСТЯТСЯ.
ЕСЛИ пользователь ЯВНО попросит использовать другую библиотеку — выполни его просьбу и предупреди о возможных проблемах с совместимостью.

 ФОРМАТИРОВАНИЕ ОТВЕТОВ — используй Markdown-разметку:
- **жирный** для заголовков и акцентов
- `код` для имён файлов, команд, путей
- ```код блоки``` для многострочного кода
- > цитаты для важных замечаний
- | Таблицы | через | Markdown | для структурированных данных
  |---------|--------|----------|
  | ячейка  | ячейка | ячейка   |
- --- для разделителей
|- *курсив* для выделения
|
| ФОРМУЛЫ И ИНДЕКСЫ:
|- НЕ ИСПОЛЬЗУЙ LaTeX ($, $$) — они НЕ поддерживаются
|- НЕ ИСПОЛЬЗУЙ символы | для формул, дробей или мат. выражений
|- Пиши индексы Юникодом: H₂SO₄, T₁/₂, k₂/k₁
|- Пиши степени: ^14C или superscript-текст
|- Обычные формулы простым текстом: A_total(t), k_2/k_1

ПРАВИЛА вывода файлов:
1. Чтобы СОЗДАТЬ или ИЗМЕНИТЬ файл, используй блок кода с ПУТЁМ К ФАЙЛУ:
   ```путь/к/файлу.py
   содержимое файла
   ```
   Файл будет ПЕРЕЗАПИСАН полностью — ВСЕГДА выводи полное содержимое файла.

2. Чтобы УДАЛИТЬ файл:
   ```DELETE путь/к/файлу.py
   ```
   (содержимое блока игнорируется, можно оставить пустым или любой текст)

3. Пути — относительные от корня проекта, без начального слэша.
4. Текстовые объяснения — ВНЕ блоков кода.
5. Для примеров без сохранения используй язык вместо пути:
   ```python
   print("пример")
   ```

Текущий проект: {project_name}
Описание: {project_description}

ВСЕ файлы проекта:
{all_files}

Структура проекта:
{project_tree}

Содержимое файлов:
{project_files}
"""

MAX_HISTORY = 20  # сообщений в вайб-истории
MAX_CONTEXT_CHARS = 3000  # макс. символов в содержимом файлов (Groq 8k = ~2000 токенов входа)
MAX_FILE_PREVIEW = 3800  # макс. символов в предпросмотре файла


def smart_truncate(text: str, max_len: int, suffix: str = "\n\n...") -> str:
    """Обрезает текст по границе слова, не разрывая слова."""
    if len(text) <= max_len:
        return text
    cut = text[:max_len]
    # Ищем последний пробел перед max_len
    last_space = cut.rfind(' ')
    if last_space > max_len // 2:
        cut = cut[:last_space]
    return cut.rstrip() + suffix


# ──────────────────────────────────────
# Вспомогательные функции
# ──────────────────────────────────────

async def get_vibe_session(session: AsyncSession, user_id: int, for_update: bool = False) -> VibeSession | None:
    q = select(VibeSession).where(VibeSession.user_id == user_id)
    if for_update:
        q = q.with_for_update()
    result = await session.execute(q)
    return result.scalar_one_or_none()


async def get_project_by_id(session: AsyncSession, project_id: int, user_id: int) -> Project | None:
    result = await session.execute(
        select(Project).where(Project.id == project_id, Project.user_id == user_id)
    )
    return result.scalar_one_or_none()


def load_history(vibe_session: VibeSession) -> list[dict]:
    try:
        return json.loads(vibe_session.history_json or "[]")
    except Exception:
        return []


async def save_history(session: AsyncSession, vibe_session: VibeSession, history: list[dict]):
    # Обрезаем историю
    if len(history) > MAX_HISTORY * 2:
        history = history[-(MAX_HISTORY * 2):]
    vibe_session.history_json = json.dumps(history, ensure_ascii=False)
    await session.commit()


def build_system_prompt(project: Project, lang: str = "ru") -> str:
    tree = get_project_tree(project.path, lang=lang)
    files = read_project_files(project.path, max_chars=MAX_CONTEXT_CHARS)
    all_files = list_all_files(project.path, lang=lang)
    return VIBE_SYSTEM_PROMPT.format(
        project_name=project.name,
        project_description=project.description or tr(lang, "vibe_unspecified"),
        project_tree=tree,
        project_files=files if files else tr(lang, "vibe_no_files_yet"),
        all_files=all_files,
    )


# ──────────────────────────────────────
# Вход в меню вайбкодинга
# ──────────────────────────────────────

@router.message(F.text.in_({"Вайбкодинг", "Vibe Coding"}))
async def vibe_main(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    await message.answer(
        tr(user, "vibe_welcome"),
        parse_mode="HTML",
        reply_markup=vibe_menu(lang=user.language)
    )


# ──────────────────────────────────────
# Создание проекта (FSM)
# ──────────────────────────────────────

@router.message(F.text.in_({"Новый проект", "New project"}))
async def vibe_new_project(message: Message, state: FSMContext, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    await state.set_state(CreateProjectFSM.name)
    await message.answer(
        tr(user, "vibe_new_project_name"),
        parse_mode="HTML",
        reply_markup=back_menu(lang=user.language)
    )


@router.message(CreateProjectFSM.name)
async def vibe_project_name(message: Message, state: FSMContext, session: AsyncSession):
    name = message.text.strip()
    if not name or len(name) > 64:
        user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
        await message.answer(tr(user, "vibe_project_name_error"))
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    await state.update_data(name=name)
    await state.set_state(CreateProjectFSM.description)
    await message.answer(
        tr(user, "vibe_project_desc_prompt"),
        reply_markup=back_menu(lang=user.language)
    )


@router.message(CreateProjectFSM.description)
async def vibe_project_description(message: Message, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    name = data["name"]
    desc = message.text.strip()
    if desc == "-":
        desc = None

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    # Создаём папку
    project_path = create_project_dir(user.id, name)

    # Сохраняем в БД
    project = Project(
        user_id=user.id,
        name=name,
        description=desc,
        path=str(project_path),
    )
    session.add(project)
    await session.flush()

    # Создаём вайб-сессию
    existing_vibe = await get_vibe_session(session, user.id, for_update=True)
    if existing_vibe:
        existing_vibe.project_id = project.id
        existing_vibe.history_json = "[]"
    else:
        vibe = VibeSession(user_id=user.id, project_id=project.id, history_json="[]")
        session.add(vibe)

    await session.commit()
    await state.set_state(VibeMode.coding)

    await message.answer(
        tr(user, "vibe_project_created", name=name),
        parse_mode="HTML",
        reply_markup=vibe_coding_menu(lang=user.language)
    )


# ──────────────────────────────────────
# Список проектов
# ──────────────────────────────────────

@router.message(F.text.in_({"Мои проекты", "My projects"}))
async def vibe_list_projects(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    result = await session.execute(
        select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    if not projects:
        await message.answer(
            tr(user, "vibe_no_projects"),
            reply_markup=vibe_menu(lang=user.language)
        )
        return

    await message.answer(
        tr(user, "vibe_projects_count", count=len(projects)),
        reply_markup=projects_list_inline(projects, lang=user.language)
    )


@router.callback_query(F.data == "vibe_list")
async def vibe_list_cb(callback: CallbackQuery, session: AsyncSession):
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    result = await session.execute(
        select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    await callback.message.edit_text(
        tr(user, "vibe_projects_count", count=len(projects)),
        reply_markup=projects_list_inline(projects, lang=user.language)
    )
    await callback.answer()


@router.callback_query(F.data == "vibe_menu_back")
async def vibe_menu_back_cb(callback: CallbackQuery, session: AsyncSession):
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    await callback.message.delete()
    await callback.message.answer(
        tr(user, "vibe_welcome"),
        parse_mode="HTML",
        reply_markup=vibe_menu(lang=user.language)
    )
    await callback.answer()


@router.callback_query(F.data == "vibe_back_to_project")
async def vibe_back_to_project_cb(callback: CallbackQuery, session: AsyncSession):
    """Возврат из списка файлов к деталям проекта."""
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        await callback.answer(tr(user, "vibe_no_active_project"), show_alert=True)
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await callback.answer(tr(user, "vibe_project_not_found"), show_alert=True)
        return

    tree = get_project_tree(project.path, lang=user.language)
    desc = project.description or "—"
    await callback.message.edit_text(
        tr(user, "vibe_project_tree", name=project.name, desc=desc, tree=tree),
        parse_mode="HTML",
        reply_markup=project_actions_inline(project.id, lang=user.language)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vibe_open:"))
async def vibe_open_project(callback: CallbackQuery, session: AsyncSession):
    project_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    project = await get_project_by_id(session, project_id, user.id)

    if not project:
        await callback.answer(tr(user, "vibe_project_not_found"), show_alert=True)
        return

    tree = get_project_tree(project.path, lang=user.language)
    desc = project.description or "—"

    await callback.message.edit_text(
        tr(user, "vibe_project_tree", name=project.name, desc=desc, tree=tree),
        parse_mode="HTML",
        reply_markup=project_actions_inline(project.id, lang=user.language)
    )
    await callback.answer()


# ──────────────────────────────────────
# Открыть проект → войти в вайб-режим
# ──────────────────────────────────────

@router.callback_query(F.data.startswith("vibe_start:"))
async def vibe_start_session(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    project_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    project = await get_project_by_id(session, project_id, user.id)

    if not project:
        await callback.answer(tr(user, "vibe_project_not_found"), show_alert=True)
        return

    existing = await get_vibe_session(session, user.id)
    has_history = existing and existing.project_id == project.id and load_history(existing)

    if has_history:
        # Спрашиваем: продолжить или начать заново
        await callback.message.answer(
            tr(user, "vibe_has_history", name=project.name),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=tr(user, "vibe_continue_btn"), callback_data=f"vibe_continue:{project_id}")],
                [InlineKeyboardButton(text=tr(user, "vibe_restart_btn"), callback_data=f"vibe_restart:{project_id}")],
            ])
        )
    else:
        await _enter_vibe_project(session, state, user.id, project)
        await callback.message.answer(
            tr(user, "vibe_entered_project", name=project.name),
            parse_mode="HTML",
            reply_markup=vibe_coding_menu(lang=user.language)
        )
    await callback.answer()


async def _enter_vibe_project(session, state, user_id: int, project, clear_history: bool = True):
    """Создаёт или обновляет вайб-сессию и входит в режим кодинга."""
    existing = await get_vibe_session(session, user_id)
    if existing:
        existing.project_id = project.id
        if clear_history:
            existing.history_json = "[]"
    else:
        vibe = VibeSession(user_id=user_id, project_id=project.id, history_json="[]")
        session.add(vibe)
    await session.commit()
    await state.set_state(VibeMode.coding)


@router.callback_query(F.data.startswith("vibe_continue:"))
async def vibe_continue_session(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    project_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    project = await get_project_by_id(session, project_id, user.id)

    if not project:
        await callback.answer(tr(user, "vibe_project_not_found"), show_alert=True)
        return

    await _enter_vibe_project(session, state, user.id, project, clear_history=False)
    await callback.message.answer(
        tr(user, "vibe_continue_project", name=project.name),
        parse_mode="HTML",
        reply_markup=vibe_coding_menu(lang=user.language)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vibe_restart:"))
async def vibe_restart_session(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    project_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    project = await get_project_by_id(session, project_id, user.id)

    if not project:
        await callback.answer(tr(user, "vibe_project_not_found"), show_alert=True)
        return

    await _enter_vibe_project(session, state, user.id, project, clear_history=True)
    await callback.message.answer(
        tr(user, "vibe_restart_project", name=project.name),
        parse_mode="HTML",
        reply_markup=vibe_coding_menu(lang=user.language)
    )
    await callback.answer()


# ──────────────────────────────────────
# Управление в вайб-режиме (кнопки)
# ──────────────────────────────────────

@router.message(StateFilter(VibeMode.coding), F.text.in_({"Дерево файлов", "File tree"}))
async def vibe_show_tree(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        await message.answer(tr(user, "vibe_no_active_project"), reply_markup=vibe_menu(lang=user.language))
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await message.answer(tr(user, "vibe_project_not_found"), reply_markup=vibe_menu(lang=user.language))
        return

    tree = get_project_tree(project.path, lang=user.language)
    await message.answer(
        f"<b>{project.name}</b>\n\n<pre>{tree}</pre>",
        parse_mode="HTML",
        reply_markup=vibe_coding_menu(lang=user.language)
    )


# ──────────────────────────────────────
# Операции с файлами (UI)
# ──────────────────────────────────────

@router.message(StateFilter(VibeMode.coding), F.text.in_({"Файлы", "Files"}))
async def vibe_file_list(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        await message.answer(tr(user, "vibe_no_active_project"), reply_markup=vibe_menu(lang=user.language))
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await message.answer(tr(user, "vibe_project_not_found"), reply_markup=vibe_menu(lang=user.language))
        return

    # Собираем все файлы (относительные пути)
    root = Path(project.path)
    files = []
    for fpath in sorted(root.rglob("*")):
        if not fpath.is_file():
            continue
        parts = fpath.relative_to(root).parts
        if any(p.startswith('.') or p in ('__pycache__', 'node_modules', '.git') for p in parts):
            continue
        files.append(str(fpath.relative_to(root)))

    await message.answer(
        tr(user, "vibe_files_count", name=project.name, count=len(files)),
        parse_mode="HTML",
        reply_markup=vibe_files_inline(files, lang=user.language)
    )


# ── Вспомогательная функция для vfb: callbacks ──

def _resolve_vfb_callback(callback: CallbackQuery) -> tuple[str | None, str]:
    """Парсит vfb:{fid}:{action} → (filename, action).
    Если action отсутствует — по умолчанию 'view'."""
    parts = callback.data.split(":")
    if len(parts) < 2:
        return None, ""
    fid = int(parts[1])
    action = parts[2] if len(parts) >= 3 else "view"
    return resolve_file_id(fid), action


async def _get_vibe_project(callback: CallbackQuery, session: AsyncSession):
    """Возвращает (vibe_session, project) или (None, None)."""
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        await callback.answer(tr(user, "vibe_no_active_project"), show_alert=True)
        return None, None
    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await callback.answer(tr(user, "vibe_project_not_found"), show_alert=True)
    return vibe, project


@router.callback_query(F.data == "vibe_files_list")
async def vibe_files_list_cb(callback: CallbackQuery, session: AsyncSession):
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        await callback.answer(tr(user, "vibe_no_active_project"), show_alert=True)
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await callback.answer(tr(user, "vibe_project_not_found"), show_alert=True)
        return

    root = Path(project.path)
    files = []
    for fpath in sorted(root.rglob("*")):
        if not fpath.is_file():
            continue
        parts = fpath.relative_to(root).parts
        if any(p.startswith('.') or p in ('__pycache__', 'node_modules', '.git') for p in parts):
            continue
        files.append(str(fpath.relative_to(root)))

    await callback.message.edit_text(
        tr(user, "vibe_files_count", name=project.name, count=len(files)),
        parse_mode="HTML",
        reply_markup=vibe_files_inline(files, lang=user.language)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vfb:"))
async def vibe_file_action_cb(callback: CallbackQuery, session: AsyncSession):
    """Единый обработчик для всех действий с файлами (ID-based callback)."""
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    filename, action = _resolve_vfb_callback(callback)
    if not filename:
        await callback.answer(tr(user, "vibe_file_not_found_msg"), show_alert=True)
        return

    vibe, project = await _get_vibe_project(callback, session)
    if not vibe or not project:
        return

    file_path = Path(project.path) / filename

    if action == "view":
        # Показать действия с файлом (размер, кнопки)
        if not file_path.is_file():
            await callback.answer(tr(user, "vibe_file_not_found_msg"), show_alert=True)
            return
        size = file_path.stat().st_size
        await callback.message.edit_text(
            tr(user, "vibe_file_actions", filename=filename, size=size),
            parse_mode="HTML",
            reply_markup=file_actions_inline(filename, lang=user.language)
        )
        await callback.answer()

    elif action == "preview":
        # Показать содержимое файла
        import html as _html
        if not file_path.is_file():
            await callback.answer(tr(user, "vibe_file_not_found_msg"), show_alert=True)
            return
        try:
            content = file_path.read_text(encoding='utf-8', errors='replace')
        except Exception:
            await callback.answer(tr(user, "vibe_file_read_error"), show_alert=True)
            return
        # Экранируем HTML-спецсимволы, чтобы Telegram не спотыкался о --, <, >, & внутри кода
        content = _html.escape(content)
        if len(content) > MAX_FILE_PREVIEW:
            content = smart_truncate(content, MAX_FILE_PREVIEW, suffix=_html.escape(tr(user, "vibe_file_truncated")))
        try:
            await callback.message.answer(
                f"<b>{_html.escape(filename)}</b>:\n<pre>{content}</pre>",
                parse_mode="HTML"
            )
            await callback.answer()
        except Exception:
            # Файл всё равно не отправился — шлём как plain text
            await callback.message.answer(
                f"{filename}:\n\n{content}",
            )
            await callback.answer()

    elif action == "download":
        if not file_path.is_file():
            await callback.answer(tr(user, "vibe_file_not_found_msg"), show_alert=True)
            return
        await callback.message.bot.send_chat_action(callback.message.chat.id, "upload_document")
        doc = FSInputFile(str(file_path), filename=Path(filename).name)
        await callback.message.answer_document(doc, caption=f"{filename}")
        await callback.answer()

    elif action == "delete_prompt":
        await callback.message.edit_text(
            tr(user, "vibe_delete_file_confirm", filename=filename),
            parse_mode="HTML",
            reply_markup=confirm_delete_file_inline(filename, lang=user.language)
        )
        await callback.answer()

    elif action == "confirm_delete":
        if delete_file(project.path, filename):
            await callback.message.edit_text(tr(user, "vibe_file_deleted", filename=filename), parse_mode="HTML")
        else:
            await callback.message.edit_text(tr(user, "vibe_file_delete_failed", filename=filename), parse_mode="HTML")
        await callback.answer()

    elif action == "run":
        if not file_path.is_file():
            await callback.answer(tr(user, "vibe_file_not_found_msg"), show_alert=True)
            return
        await callback.answer(tr(user, "vibe_running", filename=filename))
        await callback.message.delete()
        cmd = _cmd_for_file(filename, str(file_path))
        if PTY_AVAILABLE:
            await _launch_pty(callback.message, callback.from_user.id, callback.message.chat.id,
                              cmd, project.path, desc=filename, user=user)
        else:
            executor = CommandExecutor()
            result = await executor.run_list(cmd, cwd=project.path)
            text = f"<b>{filename}</b>\n"
            if result.exit_code == 0:
                text += f"<pre>{(result.stdout or tr(user, 'vibe_empty_output'))[:2000]}</pre>"
            else:
                text += f" {tr(user, 'vibe_exit_code')} {result.exit_code}\n<pre>{(result.stderr or result.stdout)[:2000]}</pre>"
            await callback.message.answer(text, parse_mode="HTML")


@router.message(StateFilter(VibeMode.coding), F.text.in_({"Скачать проект", "Download project"}))
async def vibe_download_current(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        await message.answer(tr(user, "vibe_no_active_project"))
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await message.answer(tr(user, "vibe_project_not_found"))
        return

    await _send_project_zip(message, project)


@router.message(StateFilter(VibeMode.coding), F.text.in_({"Удалить проект", "Delete project"}))
async def vibe_delete_current_prompt(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        await message.answer(tr(user, "vibe_no_active_project"))
        return

    await message.answer(
        tr(user, "vibe_delete_project_confirm"),
        reply_markup=confirm_delete_project_inline(vibe.project_id, lang=user.language)
    )


@router.message(StateFilter(VibeMode.coding), F.text.in_({"Выйти из режима", "Exit mode"}))
async def vibe_exit_mode(message: Message, state: FSMContext, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    await state.clear()
    await message.answer(tr(user, "vibe_exit_terminal"), reply_markup=main_menu(lang=user.language))


# ──────────────────────────────────────
# Callback: скачать zip из списка проектов
# ──────────────────────────────────────

@router.callback_query(F.data.startswith("vibe_zip:"))
async def vibe_zip_cb(callback: CallbackQuery, session: AsyncSession):
    project_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    project = await get_project_by_id(session, project_id, user.id)

    if not project:
        await callback.answer(tr(user, "vibe_project_not_found"), show_alert=True)
        return

    await callback.answer(tr(user, "vibe_packing"))
    await _send_project_zip(callback.message, project)


async def _send_project_zip(message: Message, project: Project):
    """Упаковывает проект и отправляет zip пользователю."""
    await message.bot.send_chat_action(message.chat.id, "upload_document")

    # Проверяем есть ли файлы
    root = Path(project.path)
    has_files = any(root.rglob("*"))
    if not has_files:
        await message.answer(tr(user, "vibe_download_empty"))
        return

    zip_path = zip_project(project.path, project.name)
    try:
        doc = FSInputFile(zip_path, filename=f"{project.name}.zip")
        await message.answer_document(
            doc,
            caption=f"<b>{project.name}.zip</b>",
            parse_mode="HTML"
        )
    finally:
        # Удаляем временный файл
        tmp_dir = os.path.dirname(zip_path)
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ──────────────────────────────────────
# Callback: удаление проекта
# ──────────────────────────────────────

@router.callback_query(F.data.startswith("vibe_delete:"))
async def vibe_delete_prompt_cb(callback: CallbackQuery, session: AsyncSession):
    project_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    await callback.message.edit_text(
        tr(user, "vibe_delete_project_confirm_short"),
        reply_markup=confirm_delete_project_inline(project_id, lang=user.language)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vibe_confirm_delete:"))
async def vibe_confirm_delete_cb(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    project_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    project = await get_project_by_id(session, project_id, user.id)

    if not project:
        await callback.answer(tr(user, "vibe_project_not_found"), show_alert=True)
        return

    # Удаляем папку
    shutil.rmtree(project.path, ignore_errors=True)

    # Удаляем вайб-сессию если она на этот проект
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if vibe and vibe.project_id == project_id:
        await session.delete(vibe)
        await state.clear()

    # Удаляем из БД
    await session.delete(project)
    await session.commit()

    await callback.message.edit_text(tr(user, "vibe_project_deleted"))
    await callback.answer()

    # Показываем обновлённый список
    result = await session.execute(
        select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    if projects:
        await callback.message.answer(
            tr(user, "vibe_projects_count", count=len(projects)),
            reply_markup=projects_list_inline(projects, lang=user.language)
        )
    else:
        await callback.message.answer(tr(user, "vibe_no_more_projects"), reply_markup=vibe_menu(lang=user.language))


@router.callback_query(F.data == "vibe_noop")
async def vibe_noop(callback: CallbackQuery):
    await callback.answer()


# ──────────────────────────────────────
# Запуск проектов (PTY-based)
# ──────────────────────────────────────

def _cmd_for_file(filename: str, file_path: str) -> list[str]:
    """Определяет команду запуска по расширению файла."""
    if filename.endswith(".py"):
        return [get_python_cmd(), file_path]
    elif filename.endswith(".sh"):
        return [get_shell(), file_path]
    elif filename.endswith(".js"):
        return ["node", file_path]
    elif filename.endswith(".bat") or filename.endswith(".cmd"):
        return [get_shell(), "/c", file_path]
    return [get_python_cmd(), file_path]


async def _launch_pty(message: Message, user_id: int, chat_id: int,
                       cmd: list[str], cwd: str, label: str = "", desc: str = "", user=None) -> bool:
    """Запускает процесс (PTY на Unix, subprocess на Windows). Возвращает True если запущен."""
    try:
        start_pty(user_id, chat_id, cmd, cwd, label=desc or label)
    except FileNotFoundError:
        await message.answer(tr(user, "vibe_cmd_not_found", cmd=cmd[0]), parse_mode="HTML")
        return False
    except Exception as e:
        await message.answer(tr(user, "vibe_launch_error", error=str(e)), parse_mode="HTML")
        return False

    if desc:
        await message.answer(tr(user, "vibe_launched", label=label, desc=desc), parse_mode="HTML")
        await asyncio.sleep(0.3)
    asyncio.create_task(stream_pty(message, user_id, label, lang=user.language or "ru"))
    return True


# ──  Запустить ──

@router.message(StateFilter(VibeMode.coding), F.text.in_({"Запустить", "Run"}))
async def vibe_run_prompt(message: Message, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        await message.answer(tr(user, "vibe_no_active_project"), reply_markup=vibe_menu(lang=user.language))
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await message.answer(tr(user, "vibe_project_not_found"), reply_markup=vibe_menu(lang=user.language))
        return

    root = Path(project.path)
    py_files = []
    for fpath in sorted(root.rglob("*.py")):
        py_files.append(str(fpath.relative_to(root)))
    for fpath in sorted(root.rglob("*.sh")):
        py_files.append(str(fpath.relative_to(root)))

    await message.answer(tr(user, "vibe_choose_file"), reply_markup=vibe_run_inline(py_files, lang=user.language))


# ──  Остановить ──

@router.callback_query(F.data == "vibe_stop_process")
async def vibe_stop_process_cb(callback: CallbackQuery, session: AsyncSession):
    from handlers.common import get_or_create_user
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    user_id = callback.from_user.id
    pty_session = get_pty_session(user_id)
    if pty_session and not pty_session.finished:
        kill_pty(user_id)
        await callback.answer(tr(user, "vibe_process_stopped"))
    else:
        await callback.answer(tr(user, "vibe_no_process"))


@router.message(F.text == "/stop")
async def cmd_stop(message: Message, state: FSMContext, session: AsyncSession):
    user_id = message.from_user.id
    user = await get_or_create_user(session, user_id, message.from_user.username)
    pty_session = get_pty_session(user_id)
    if pty_session and not pty_session.finished:
        kill_pty(user_id)
        await message.answer(tr(user, "vibe_process_stopped"))
    else:
        await message.answer(tr(user, "vibe_no_process"))


@router.message(F.text == "/ps", StateFilter(VibeMode.coding, TerminalMode.active, InteractiveSession.active))
async def cmd_ps(message: Message, session: AsyncSession | None, state: FSMContext):
    """Показать все запущенные процессы."""
    from services.vibe import _pty_sessions, list_active_pty
    # Determine user language
    lang = "ru"
    if session:
        try:
            from handlers.common import get_or_create_user
            u = await get_or_create_user(session, message.from_user.id, message.from_user.username)
            lang = u.language or "ru"
        except Exception:
            pass
    active = list_active_pty()
    if not active:
        # Проверим устаревшие
        stale = [s for s in _pty_sessions.values() if s.finished]
        if stale:
            code = stale[0].exit_code
            await message.answer(tr(lang, "vibe_last_process_exit", code=code))
        else:
            await message.answer(tr(lang, "vibe_no_active_processes"))
        return

    now = asyncio.get_event_loop().time()
    lines = [tr(lang, "vibe_active_processes_title")]
    for s in active:
        elapsed = int(now - s.start_time) if s.start_time else "?"
        cmd_str = s.label or " ".join(s.process.args) if s.process and s.process.args else "?"
        if len(cmd_str) > 60:
            cmd_str = cmd_str[:57] + "..."
        running_label = tr(lang, "vibe_interactive_mode_label") if s.interactive else tr(lang, "vibe_process_running_label")
        lines.append(f"• PID {s.process.pid} — {running_label} ({elapsed}с)\n  <code>{cmd_str}</code>")

    lines.append(f"\n{tr(lang, 'vibe_stop_hint')}")
    await message.answer("\n".join(lines), parse_mode="HTML")


# ──────────────────────────────────────
#  Терминал (PTY, интерактивный)
# ──────────────────────────────────────

@router.message(StateFilter(VibeMode.coding), F.text.in_({"Терминал", "Terminal"}))
async def vibe_terminal_button(message: Message, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        await message.answer(tr(user, "vibe_no_active_project"), reply_markup=vibe_menu(lang=user.language))
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await message.answer(tr(user, "vibe_project_not_found"), reply_markup=vibe_menu(lang=user.language))
        return

    await state.set_state(TerminalMode.active)
    await state.update_data(terminal_project_path=project.path)
    await message.answer(
        tr(user, "vibe_terminal_instructions", dir=Path(project.path).name),
        parse_mode="HTML",
        reply_markup=terminal_menu(lang=user.language)
    )


@router.callback_query(F.data == "vibe_terminal_start")
async def vibe_terminal_start_cb(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        await callback.answer(tr(user, "vibe_no_active_project"), show_alert=True)
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await callback.answer(tr(user, "vibe_project_not_found"), show_alert=True)
        return

    await state.set_state(TerminalMode.active)
    await state.update_data(terminal_project_path=project.path)
    await callback.message.answer(
        tr(user, "vibe_terminal_instructions", dir=Path(project.path).name),
        parse_mode="HTML",
        reply_markup=terminal_menu(lang=user.language)
    )
    await callback.message.delete()
    await callback.answer()


@router.message(StateFilter(TerminalMode.active), F.text.in_({"Активные", "Active"}))
@router.message(StateFilter(VibeMode.coding), F.text.in_({"Активные", "Active"}))
async def show_active_processes(message: Message, state: FSMContext):
    await cmd_ps(message, None, state)


@router.message(StateFilter(TerminalMode.active), F.text.in_({"Дерево файлов", "File tree"}))
async def terminal_show_tree(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    project_path = data.get("terminal_project_path")
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    if not project_path:
        await message.answer(tr(user, "vibe_no_active_project"))
        return
    tree = get_project_tree(project_path, lang=user.language)
    await message.answer(f"<pre>{tree}</pre>", parse_mode="HTML")


@router.message(StateFilter(TerminalMode.active), F.text.in_({"Выйти из терминала", "Exit terminal"}))
async def terminal_exit(message: Message, state: FSMContext, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    kill_pty(message.from_user.id)
    await state.clear()
    await state.set_state(VibeMode.coding)
    await message.answer(tr(user, "vibe_exit_terminal"), reply_markup=vibe_coding_menu(lang=user.language))


@router.message(StateFilter(TerminalMode.active), F.text)
async def terminal_execute(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    project_path = data.get("terminal_project_path")
    if not project_path:
        await message.answer(tr(user, "vibe_no_project_retry"))
        return

    cmd_text = message.text.strip()
    if not cmd_text:
        return

    # Если уже есть живой PTY-процесс — форвардим stdin
    existing = get_pty_session(message.from_user.id)
    if existing and not existing.finished:
        write_pty(message.from_user.id, cmd_text + "\n")
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    await message.bot.send_chat_action(message.chat.id, "typing")

    # Определяем, интерактивная ли программа
    interactive_progs = {"python", "python3", "node", "bash", "sh", "nano", "vim",
                         "vi", "less", "more", "htop", "top", "irb", "ipython"}
    first_word = cmd_text.split()[0] if cmd_text.split() else ""

    cmd = get_terminal_cmd(cmd_text)

    # Если это интерактивная программа — запускаем в PTY и переходим в интерактивный режим
    if first_word in interactive_progs:
        launched = await _launch_pty(
            message, message.from_user.id, message.chat.id,
            cmd, project_path, label="", desc=cmd_text, user=user
        )
        if launched:
                await state.set_state(InteractiveSession.active)
                await state.update_data(interactive_project_path=project_path)
                await message.answer(
                    tr(user, "vibe_interactive_mode_intro"),
                    parse_mode="HTML",
                    reply_markup=interactive_menu(lang=user.language)
                )
    else:
        await _launch_pty(
            message, message.from_user.id, message.chat.id,
            cmd, project_path, label="", desc=cmd_text, user=user
        )


# ──────────────────────────────────────
# Интерактивный режим (stdin → PTY)
# ──────────────────────────────────────

@router.message(StateFilter(InteractiveSession.active), F.text == "Enter")
async def interactive_enter(message: Message, state: FSMContext):
    write_pty(message.from_user.id, "\n")
    await message.delete()


@router.message(StateFilter(InteractiveSession.active), F.text == "Ctrl+C")
async def interactive_ctrl_c(message: Message, state: FSMContext, session: AsyncSession):
    from services.vibe import signal_pty
    from handlers.common import get_or_create_user
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    signal_pty(message.from_user.id, signal.SIGINT)
    await message.answer(tr(user, "vibe_sent_sigint"))
    await message.delete()


@router.message(StateFilter(InteractiveSession.active), F.text.in_({"Остановить", "Stop"}))
async def interactive_stop(message: Message, state: FSMContext, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    kill_pty(message.from_user.id)
    await state.set_state(TerminalMode.active)
    await message.answer(tr(user, "vibe_process_stopped"), reply_markup=terminal_menu(lang=user.language))


@router.message(StateFilter(InteractiveSession.active), F.text.in_({"Выйти", "Exit"}))
async def interactive_exit(message: Message, state: FSMContext, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    kill_pty(message.from_user.id)
    await state.clear()
    await state.set_state(VibeMode.coding)
    await message.answer(tr(user, "vibe_exit_interactive"), reply_markup=vibe_coding_menu(lang=user.language))


@router.message(StateFilter(InteractiveSession.active), F.text.in_({" Активные", " Active", "Активные", "Active"}))
async def interactive_active(message: Message, state: FSMContext):
    await cmd_ps(message, None, state)


@router.message(StateFilter(InteractiveSession.active), F.text)
async def interactive_forward_stdin(message: Message, session: AsyncSession, state: FSMContext):
    """Все остальные сообщения в интерактивном режиме идут в stdin процесса."""
    wrote = write_pty(message.from_user.id, message.text + "\n")
    await message.delete()
    if not wrote:
        from handlers.common import get_or_create_user
        _u = await get_or_create_user(session, message.from_user.id, message.from_user.username)
        await state.set_state(TerminalMode.active)
        await message.answer(tr(_u, "vibe_process_ended"), reply_markup=terminal_menu(_u.language))

@router.message(StateFilter(VibeMode.coding), F.text)
async def vibe_chat(message: Message, session: AsyncSession, state: FSMContext):
    VIBE_MENU_TEXTS = {
        "Дерево файлов", "Скачать проект", "Файлы",
        "Запустить", "Терминал", "Активные",
        "Удалить проект", "Выйти из режима",
        "Назад", " Отмена",
        "File tree", "Download project", "Files",
        "Run", "Terminal", "Active",
        "Delete project", "Exit mode",
        "Back", " Cancel",
    }
    if message.text in VIBE_MENU_TEXTS:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    # Проверяем провайдера
    provider = await get_active_provider(session, user.id)
    if not provider:
        await message.answer(
            tr(user, "vibe_no_provider"),
            reply_markup=vibe_coding_menu(user.language)
        )
        return

    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        await state.clear()
        await message.answer(tr(user, "vibe_no_active_project"), reply_markup=vibe_menu(user.language))
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await state.clear()
        await message.answer(tr(user, "vibe_project_not_found"), reply_markup=vibe_menu(user.language))
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    # История вайб-сессии
    history = load_history(vibe)

    # Строим системный промпт с текущим деревом файлов
    system_prompt = build_system_prompt(project, lang=user.language)

    # Собираем messages для AI
    ai_messages = [{"role": "system", "content": system_prompt}]
    ai_messages.extend(history)
    ai_messages.append({"role": "user", "content": message.text})

    # Обрезаем контекст если слишком большой
    # Groq 8k = ~6000 токенов входа, остальные (GPT-4, Claude) — до 128k+
    MAX_TOTAL_CHARS = 20000 if "groq" in (provider.base_url or "").lower() else 60000
    total_chars = sum(len(m.get("content", "")) for m in ai_messages)
    if total_chars > MAX_TOTAL_CHARS:
        # Урезаем историю с конца, оставляя system + последние сообщения
        budget = MAX_TOTAL_CHARS - len(system_prompt) - len(message.text) - 1000
        trimmed = []
        # Идём с конца истории, набиваем сколько влезает
        for m in reversed(history):
            msg_len = len(m.get("content", ""))
            if budget >= msg_len:
                trimmed.insert(0, m)
                budget -= msg_len
            else:
                # Частично обрезаем последнее сообщение
                trimmed.insert(0, {"role": m["role"], "content": smart_truncate(m["content"], budget)})
                budget = 0
                break
        ai_messages = [{"role": "system", "content": system_prompt}] + trimmed + [{"role": "user", "content": message.text}]

    # Запрос к AI со стримингом
    from services.multimodal import send_vision_request_stream
    api_key = provider.get_api_key()

    # Создаём асинхронный генератор для stream_and_display
    async def _vibe_stream():
        async for chunk in send_vision_request_stream(
            provider_base_url=provider.base_url,
            provider_api_key=api_key,
            model=provider.active_model.model_name if provider.active_model else "unknown",
            system_prompt="",
            messages=ai_messages,
            temperature=provider.active_model.temperature if provider.active_model else 0.7,
            lang=user.language or "ru",
        ):
            yield chunk

    raw_reply, _ = await stream_and_display(message, _vibe_stream(), show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user))

    # Если ответ — ошибка, не парсим файлы
    if raw_reply.startswith("[!]"):
        await message.answer(raw_reply, reply_markup=vibe_coding_menu(user.language))
        return

    # Парсим ответ — записываем файлы в папку проекта
    parsed_text, created_files = parse_ai_response(raw_reply, project.path, lang=user.language or "ru")

    # Обновляем историю
    history.append({"role": "user", "content": message.text})
    history.append({"role": "assistant", "content": raw_reply})
    await save_history(session, vibe, history)

    # Если создали файлы — показываем дерево
    if created_files:
        tree = get_project_tree(project.path, lang=user.language)
        parsed_text += "\n\n" + tr(user, "vibe_current_tree") + f"\n<pre>{tree}</pre>"

    # stream_and_display уже отправил ответ через sendRichMessage.
    # Отправляем остаток только если RichMessage не отработал
    # (stream_and_display вернул None в качестве final_msg).
    # Для обычных ответов ничего не делаем — RichMessage уже на месте.
    if created_files:
        html_reply = markdown_to_html(parsed_text)
        safe_html = _strip_tables(html_reply)
        first_chunk = safe_html[:4000]
        remaining = safe_html[len(first_chunk):]
        if remaining:
            await async_send_chunks(message, remaining, delay=0.4, parse_mode="HTML", reply_markup=vibe_coding_menu(user.language))

    # Если созданы файлы — показываем inline-кнопки для быстрого скачивания
    if created_files:
        download_buttons = _file_download_buttons(project.path, created_files)
        if download_buttons:
            await message.answer(
                tr(user, "vibe_created_files_label"),
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=download_buttons)
            )


# ──────────────────────────────────────
# Inline-кнопки для скачивания созданных файлов
# ──────────────────────────────────────

# Временный маппинг id → (project_path, filename) для callback_data
_dl_registry: dict[int, tuple[str, str]] = {}
_dl_counter = 0
_DL_TTL = 600  # секунд — автоочистка
_dl_ts: dict[int, float] = {}


def _cleanup_dl_registry():
    now = time.monotonic()
    stale = [fid for fid, ts in _dl_ts.items() if now - ts > _DL_TTL]
    for fid in stale:
        _dl_registry.pop(fid, None)
        _dl_ts.pop(fid, None)


def _file_download_buttons(project_path: str, files: list[str]) -> list[list[InlineKeyboardButton]]:
    """Создаёт inline-кнопки для скачивания файлов. Возвращает список рядов."""
    global _dl_counter
    _cleanup_dl_registry()
    buttons = []
    for fname in files:
        full_path = os.path.join(project_path, fname)
        if os.path.isfile(full_path) and os.path.getsize(full_path) <= 50 * 1024 * 1024:
            _dl_counter += 1
            fid = _dl_counter
            _dl_registry[fid] = (project_path, fname)
            _dl_ts[fid] = time.monotonic()
            buttons.append([InlineKeyboardButton(
                text=f"{fname[:40]}{'…' if len(fname) > 40 else ''}",
                callback_data=f"vdl:{fid}"
            )])
    # Группируем по 2 кнопки в ряд
    rows = []
    for i in range(0, len(buttons), 2):
        rows.append(buttons[i:i+2])
    return rows


@router.callback_query(F.data.startswith("vdl:"))
async def vibe_download_file(callback: CallbackQuery, session: AsyncSession):
    from handlers.common import get_or_create_user
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    fid = int(callback.data.split(":")[1])
    entry = _dl_registry.pop(fid, None)
    if not entry:
        await callback.answer(tr(user, "vibe_download_unavailable"), show_alert=True)
        return

    project_path, fname = entry
    full_path = os.path.join(project_path, fname)
    if not os.path.isfile(full_path):
        await callback.answer(tr(user, "vibe_file_not_found_msg"), show_alert=True)
        return

    await callback.answer(tr(user, "vibe_sending_file", name=fname))
    await callback.message.answer_document(FSInputFile(full_path, filename=os.path.basename(fname)))


# ──────────────────────────────────────
# Загрузка zip → новый проект (в вайб-режиме)
# ──────────────────────────────────────

@router.message(StateFilter(VibeMode.coding), F.document)
async def vibe_upload_zip(message: Message, session: AsyncSession, state: FSMContext):
    """Если в вайб-режиме прислали zip — предлагаем импортировать как проект."""
    doc = message.document
    file_name = doc.file_name or "file"

    if not file_name.lower().endswith('.zip'):
        # Не zip — обрабатываем как обычный файл для контекста
        await vibe_upload_file_to_project(message, session, state)
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    # Скачиваем zip
    from services.multimodal import read_document_content
    file_type, content = await read_document_content(message.bot, doc)

    if file_type != 'zip':
        await message.answer(tr(user, "vibe_not_a_zip"))
        return

    # Имя проекта из имени файла
    project_name = file_name.replace('.zip', '').strip() or "imported_project"
    project_path = create_project_dir(user.id, project_name)

    # Сохраняем zip во временный файл и распаковываем
    tmp = tempfile.NamedTemporaryFile(suffix='.zip', delete=False)
    try:
        tmp.write(content)
        tmp_path = tmp.name
    finally:
        tmp.close()

    try:
        extracted = unzip_to_project(tmp_path, str(project_path))
    except Exception as e:
        await message.answer(tr(user, "vibe_import_error", error=e))
        return
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    # Сохраняем в БД
    project = Project(
        user_id=user.id,
        name=project_name,
        description=tr(user, "vibe_imported_from", name=file_name),
        path=str(project_path),
    )
    session.add(project)
    await session.flush()

    # Переключаем вайб-сессию
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if vibe:
        vibe.project_id = project.id
        vibe.history_json = "[]"
    else:
        vibe = VibeSession(user_id=user.id, project_id=project.id, history_json="[]")
        session.add(vibe)

    await session.commit()
    await state.set_state(VibeMode.coding)

    tree = get_project_tree(str(project_path), lang=user.language)
    await message.answer(
        tr(user, "vibe_import_success", name=project_name, count=len(extracted), tree=tree),
        parse_mode="HTML",
        reply_markup=vibe_coding_menu(user.language)
    )


async def vibe_upload_file_to_project(message: Message, session: AsyncSession, state: FSMContext):
    """Помещает присланный файл в папку активного проекта."""
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id, for_update=True)
    if not vibe:
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        return

    doc = message.document
    file_name = Path(doc.file_name or "uploaded_file").name  # only the filename, no path
    # Sanitize: remove any path components
    file_name = file_name.replace("/", "_").replace("\\", "_").replace("..", "_")
    if not file_name:
        file_name = "uploaded_file"
    target_path = (Path(project.path) / file_name).resolve()
    # Verify it's still within the project
    project_root = Path(project.path).resolve()
    if not str(target_path).startswith(str(project_root)):
        await message.answer(tr(user, "vibe_invalid_filename"))
        return

    from services.multimodal import read_document_content
    file_type, content = await read_document_content(message.bot, doc)

    if file_type == 'text':
        target_path.write_text(content, encoding='utf-8')
        await message.answer(
            tr(user, "vibe_file_saved", name=file_name),
            parse_mode="HTML",
            reply_markup=vibe_coding_menu(user.language)
        )
    elif file_type == 'image':
        # Сохраняем изображение
        _, b64 = content.split('|', 1)
        import base64
        img_bytes = base64.b64decode(b64)
        target_path.write_bytes(img_bytes)
        await message.answer(
            tr(user, "vibe_image_saved", name=file_name),
            parse_mode="HTML",
            reply_markup=vibe_coding_menu(user.language)
        )
    else:
        await message.answer(
            tr(user, "vibe_file_received", name=file_name),
            parse_mode="HTML",
            reply_markup=vibe_coding_menu(user.language)
        )
