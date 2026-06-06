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
from pathlib import Path

from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.types import Message, CallbackQuery, FSInputFile, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete as sql_delete

from database.models import User, Provider, Project, VibeSession
from handlers.common import get_or_create_user, is_reasoning_enabled
from handlers.chat import get_active_provider, markdown_to_html, split_text, stream_and_display, async_send_chunks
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
)
from services.ai_client import send_message
from states.vibe import CreateProjectFSM, VibeMode, TerminalMode, InteractiveSession

router = Router()

# Системный промпт для вайб-режима
VIBE_SYSTEM_PROMPT = """Ты — опытный программист и архитектор ПО, помогающий пользователю создавать проекты.
Ты имеешь ПОЛНЫЙ КОНТРОЛЬ над файлами проекта: можешь создавать, редактировать и удалять файлы.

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


# ──────────────────────────────────────
# Вспомогательные функции
# ──────────────────────────────────────

async def get_vibe_session(session: AsyncSession, user_id: int) -> VibeSession | None:
    result = await session.execute(
        select(VibeSession).where(VibeSession.user_id == user_id)
    )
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


def build_system_prompt(project: Project) -> str:
    tree = get_project_tree(project.path)
    files = read_project_files(project.path)
    all_files = list_all_files(project.path)
    return VIBE_SYSTEM_PROMPT.format(
        project_name=project.name,
        project_description=project.description or "не указано",
        project_tree=tree,
        project_files=files if files else "(файлов пока нет)",
        all_files=all_files,
    )


# ──────────────────────────────────────
# Вход в меню вайбкодинга
# ──────────────────────────────────────

@router.message(F.text == "🖥️ Вайбкодинг")
async def vibe_main(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    # Проверяем текущую сессию
    vibe = await get_vibe_session(session, user.id)
    if vibe:
        project_result = await session.execute(
            select(Project).where(Project.id == vibe.project_id)
        )
        project = project_result.scalar_one_or_none()
        if project:
            await state.set_state(VibeMode.coding)
            await message.answer(
                f"🖥️ Активный проект: <b>{project.name}</b>\n\n"
                f"Просто пиши — я буду помогать с кодом и создавать файлы в твоём проекте.",
                parse_mode="HTML",
                reply_markup=vibe_coding_menu()
            )
            return

    await message.answer(
        "🖥️ <b>Вайбкодинг</b>\n\n"
        "Здесь ты можешь создавать проекты с помощью ИИ. "
        "Все файлы сохраняются в изолированном рабочем пространстве.",
        parse_mode="HTML",
        reply_markup=vibe_menu()
    )


# ──────────────────────────────────────
# Создание проекта (FSM)
# ──────────────────────────────────────

@router.message(F.text == "➕ Новый проект")
async def vibe_new_project(message: Message, state: FSMContext):
    await state.set_state(CreateProjectFSM.name)
    await message.answer(
        "📁 Введи название проекта:\n"
        "<i>Например: my_bot, web_shop, telegram_parser</i>",
        parse_mode="HTML",
        reply_markup=back_menu()
    )


@router.message(CreateProjectFSM.name)
async def vibe_project_name(message: Message, state: FSMContext, session: AsyncSession):
    name = message.text.strip()
    if not name or len(name) > 64:
        await message.answer("⚠️ Название должно быть от 1 до 64 символов. Попробуй снова:")
        return

    await state.update_data(name=name)
    await state.set_state(CreateProjectFSM.description)
    await message.answer(
        "📝 Кратко опиши проект (необязательно).\n"
        "Или отправь «-» чтобы пропустить:",
        reply_markup=back_menu()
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
    existing_vibe = await get_vibe_session(session, user.id)
    if existing_vibe:
        existing_vibe.project_id = project.id
        existing_vibe.history_json = "[]"
    else:
        vibe = VibeSession(user_id=user.id, project_id=project.id, history_json="[]")
        session.add(vibe)

    await session.commit()
    await state.set_state(VibeMode.coding)

    await message.answer(
        f"✅ Проект <b>{name}</b> создан!\n\n"
        f"📂 Рабочая папка готова. Просто описывай что хочешь сделать — "
        f"я буду создавать файлы прямо в проекте.",
        parse_mode="HTML",
        reply_markup=vibe_coding_menu()
    )


# ──────────────────────────────────────
# Список проектов
# ──────────────────────────────────────

@router.message(F.text == "📂 Мои проекты")
async def vibe_list_projects(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    result = await session.execute(
        select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()

    if not projects:
        await message.answer(
            "У тебя пока нет проектов.\nСоздай первый через «➕ Новый проект».",
            reply_markup=vibe_menu()
        )
        return

    await message.answer(
        f"📂 Твои проекты ({len(projects)}):",
        reply_markup=projects_list_inline(projects)
    )


@router.callback_query(F.data == "vibe_list")
async def vibe_list_cb(callback: CallbackQuery, session: AsyncSession):
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    result = await session.execute(
        select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    await callback.message.edit_text(
        f"📂 Твои проекты ({len(projects)}):",
        reply_markup=projects_list_inline(projects)
    )
    await callback.answer()


@router.callback_query(F.data == "vibe_menu_back")
async def vibe_menu_back_cb(callback: CallbackQuery):
    await callback.message.edit_text(
        "🖥️ <b>Вайбкодинг</b>\n\n"
        "Здесь ты можешь создавать проекты с помощью ИИ. "
        "Все файлы сохраняются в изолированном рабочем пространстве.",
        parse_mode="HTML",
        reply_markup=vibe_menu()
    )
    await callback.answer()


@router.callback_query(F.data == "vibe_back_to_project")
async def vibe_back_to_project_cb(callback: CallbackQuery, session: AsyncSession):
    """Возврат из списка файлов к деталям проекта."""
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await callback.answer("Нет активного проекта.", show_alert=True)
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await callback.answer("Проект не найден.", show_alert=True)
        return

    tree = get_project_tree(project.path)
    desc = project.description or "—"
    await callback.message.edit_text(
        f"📁 <b>{project.name}</b>\n"
        f"📝 {desc}\n\n"
        f"<pre>{tree}</pre>",
        parse_mode="HTML",
        reply_markup=project_actions_inline(project.id)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vibe_open:"))
async def vibe_open_project(callback: CallbackQuery, session: AsyncSession):
    project_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    project = await get_project_by_id(session, project_id, user.id)

    if not project:
        await callback.answer("Проект не найден.", show_alert=True)
        return

    tree = get_project_tree(project.path)
    desc = project.description or "—"

    await callback.message.edit_text(
        f"📁 <b>{project.name}</b>\n"
        f"📝 {desc}\n\n"
        f"<pre>{tree}</pre>",
        parse_mode="HTML",
        reply_markup=project_actions_inline(project.id)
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
        await callback.answer("Проект не найден.", show_alert=True)
        return

    existing = await get_vibe_session(session, user.id)
    has_history = existing and existing.project_id == project.id and load_history(existing)

    if has_history:
        # Спрашиваем: продолжить или начать заново
        await callback.message.answer(
            f"📂 У тебя есть история диалога по проекту <b>{project.name}</b>.\n"
            "Продолжить с того места или начать заново?",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="▶️ Продолжить", callback_data=f"vibe_continue:{project_id}")],
                [InlineKeyboardButton(text="🔄 Начать заново", callback_data=f"vibe_restart:{project_id}")],
            ])
        )
    else:
        await _enter_vibe_project(session, state, user.id, project)
        await callback.message.answer(
            f"🖥️ Вошёл в проект <b>{project.name}</b>.\n\n"
            f"Описывай задачу — я создам нужные файлы!",
            parse_mode="HTML",
            reply_markup=vibe_coding_menu()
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
        await callback.answer("Проект не найден.", show_alert=True)
        return

    await _enter_vibe_project(session, state, user.id, project, clear_history=False)
    await callback.message.answer(
        f"🖥️ Продолжаю работу над <b>{project.name}</b>.\n"
        "История диалога сохранена.",
        parse_mode="HTML",
        reply_markup=vibe_coding_menu()
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vibe_restart:"))
async def vibe_restart_session(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    project_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    project = await get_project_by_id(session, project_id, user.id)

    if not project:
        await callback.answer("Проект не найден.", show_alert=True)
        return

    await _enter_vibe_project(session, state, user.id, project, clear_history=True)
    await callback.message.answer(
        f"🖥️ Начинаю заново в проекте <b>{project.name}</b>.",
        parse_mode="HTML",
        reply_markup=vibe_coding_menu()
    )
    await callback.answer()


# ──────────────────────────────────────
# Управление в вайб-режиме (кнопки)
# ──────────────────────────────────────

@router.message(StateFilter(VibeMode.coding), F.text == "📁 Дерево файлов")
async def vibe_show_tree(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await message.answer("Нет активного проекта.", reply_markup=vibe_menu())
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await message.answer("Проект не найден.", reply_markup=vibe_menu())
        return

    tree = get_project_tree(project.path)
    await message.answer(
        f"📁 <b>{project.name}</b>\n\n<pre>{tree}</pre>",
        parse_mode="HTML",
        reply_markup=vibe_coding_menu()
    )


# ──────────────────────────────────────
# Операции с файлами (UI)
# ──────────────────────────────────────

@router.message(StateFilter(VibeMode.coding), F.text == "📂 Файлы")
async def vibe_file_list(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await message.answer("Нет активного проекта.", reply_markup=vibe_menu())
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await message.answer("Проект не найден.", reply_markup=vibe_menu())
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
        f"📂 Файлы проекта <b>{project.name}</b> ({len(files)}):",
        parse_mode="HTML",
        reply_markup=vibe_files_inline(files)
    )


# ── Вспомогательная функция для vfb: callbacks ──

def _resolve_vfb_callback(callback: CallbackQuery) -> tuple[str | None, str]:
    """Парсит vfb:{fid}:{action} → (filename, action)."""
    parts = callback.data.split(":")
    if len(parts) < 3:
        return None, ""
    fid = int(parts[1])
    action = parts[2]
    return resolve_file_id(fid), action


async def _get_vibe_project(callback: CallbackQuery, session: AsyncSession):
    """Возвращает (vibe_session, project) или (None, None)."""
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await callback.answer("Нет активного проекта.", show_alert=True)
        return None, None
    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await callback.answer("Проект не найден.", show_alert=True)
    return vibe, project


@router.callback_query(F.data == "vibe_files_list")
async def vibe_files_list_cb(callback: CallbackQuery, session: AsyncSession):
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await callback.answer("Нет активного проекта.", show_alert=True)
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await callback.answer("Проект не найден.", show_alert=True)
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
        f"📂 Файлы проекта <b>{project.name}</b> ({len(files)}):",
        parse_mode="HTML",
        reply_markup=vibe_files_inline(files)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vfb:"))
async def vibe_file_action_cb(callback: CallbackQuery, session: AsyncSession):
    """Единый обработчик для всех действий с файлами (ID-based callback)."""
    filename, action = _resolve_vfb_callback(callback)
    if not filename:
        await callback.answer("Файл не найден в кэше.", show_alert=True)
        return

    vibe, project = await _get_vibe_project(callback, session)
    if not vibe or not project:
        return

    file_path = Path(project.path) / filename

    if action == "view":
        # Показать действия с файлом (размер, кнопки)
        if not file_path.is_file():
            await callback.answer("Файл не найден.", show_alert=True)
            return
        size = file_path.stat().st_size
        await callback.message.edit_text(
            f"📄 <b>{filename}</b> ({size} байт)\n\nВыбери действие:",
            parse_mode="HTML",
            reply_markup=file_actions_inline(filename)
        )
        await callback.answer()

    elif action == "preview":
        # Показать содержимое файла
        if not file_path.is_file():
            await callback.answer("Файл не найден.", show_alert=True)
            return
        try:
            content = file_path.read_text(encoding='utf-8', errors='replace')
        except Exception:
            await callback.answer("Не удалось прочитать файл.", show_alert=True)
            return
        if len(content) > 3800:
            content = content[:3800] + "\n\n... (файл обрезан)"
        await callback.message.answer(
            f"📄 <b>{filename}</b>:\n<pre>{content}</pre>",
            parse_mode="HTML"
        )
        await callback.answer()

    elif action == "download":
        if not file_path.is_file():
            await callback.answer("Файл не найден.", show_alert=True)
            return
        await callback.message.bot.send_chat_action(callback.message.chat.id, "upload_document")
        doc = FSInputFile(str(file_path), filename=Path(filename).name)
        await callback.message.answer_document(doc, caption=f"📄 {filename}")
        await callback.answer()

    elif action == "delete_prompt":
        await callback.message.edit_text(
            f"🗑 Удалить файл <b>{filename}</b>?",
            parse_mode="HTML",
            reply_markup=confirm_delete_file_inline(filename)
        )
        await callback.answer()

    elif action == "confirm_delete":
        if delete_file(project.path, filename):
            await callback.message.edit_text(f"🗑 Файл <b>{filename}</b> удалён.", parse_mode="HTML")
        else:
            await callback.message.edit_text(f"⚠️ Не удалось удалить <b>{filename}</b>.", parse_mode="HTML")
        await callback.answer()

    elif action == "run":
        if not file_path.is_file():
            await callback.answer("Файл не найден.", show_alert=True)
            return
        await callback.answer(f"Запускаю {filename}...")
        await callback.message.delete()
        cmd = _cmd_for_file(filename, str(file_path))
        await _launch_pty(callback.message, callback.from_user.id, callback.message.chat.id,
                          cmd, project.path, desc=filename)


@router.message(StateFilter(VibeMode.coding), F.text == "📤 Скачать проект")
async def vibe_download_current(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await message.answer("Нет активного проекта.")
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await message.answer("Проект не найден.")
        return

    await _send_project_zip(message, project)


@router.message(StateFilter(VibeMode.coding), F.text == "🗑️ Удалить проект")
async def vibe_delete_current_prompt(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await message.answer("Нет активного проекта.")
        return

    await message.answer(
        "⚠️ Удалить текущий проект? Все файлы будут удалены безвозвратно.",
        reply_markup=confirm_delete_project_inline(vibe.project_id)
    )


@router.message(StateFilter(VibeMode.coding), F.text == "🚪 Выйти из режима")
async def vibe_exit_mode(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Вышел из вайб-режима.", reply_markup=vibe_menu())


# ──────────────────────────────────────
# Callback: скачать zip из списка проектов
# ──────────────────────────────────────

@router.callback_query(F.data.startswith("vibe_zip:"))
async def vibe_zip_cb(callback: CallbackQuery, session: AsyncSession):
    project_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    project = await get_project_by_id(session, project_id, user.id)

    if not project:
        await callback.answer("Проект не найден.", show_alert=True)
        return

    await callback.answer("Упаковываю архив...")
    await _send_project_zip(callback.message, project)


async def _send_project_zip(message: Message, project: Project):
    """Упаковывает проект и отправляет zip пользователю."""
    await message.bot.send_chat_action(message.chat.id, "upload_document")

    # Проверяем есть ли файлы
    root = Path(project.path)
    has_files = any(root.rglob("*"))
    if not has_files:
        await message.answer("⚠️ Проект пустой — создай хотя бы один файл!")
        return

    zip_path = zip_project(project.path, project.name)
    try:
        doc = FSInputFile(zip_path, filename=f"{project.name}.zip")
        await message.answer_document(
            doc,
            caption=f"📦 <b>{project.name}.zip</b>",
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
    await callback.message.edit_text(
        "⚠️ Удалить проект? Все файлы будут удалены безвозвратно.",
        reply_markup=confirm_delete_project_inline(project_id)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vibe_confirm_delete:"))
async def vibe_confirm_delete_cb(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    project_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    project = await get_project_by_id(session, project_id, user.id)

    if not project:
        await callback.answer("Проект не найден.", show_alert=True)
        return

    # Удаляем папку
    shutil.rmtree(project.path, ignore_errors=True)

    # Удаляем вайб-сессию если она на этот проект
    vibe = await get_vibe_session(session, user.id)
    if vibe and vibe.project_id == project_id:
        await session.delete(vibe)
        await state.clear()

    # Удаляем из БД
    await session.delete(project)
    await session.commit()

    await callback.message.edit_text(f"🗑️ Проект удалён.")
    await callback.answer()

    # Показываем обновлённый список
    result = await session.execute(
        select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    if projects:
        await callback.message.answer(
            f"📂 Твои проекты ({len(projects)}):",
            reply_markup=projects_list_inline(projects)
        )
    else:
        await callback.message.answer("Проектов больше нет.", reply_markup=vibe_menu())


@router.callback_query(F.data == "vibe_noop")
async def vibe_noop(callback: CallbackQuery):
    await callback.answer()


# ──────────────────────────────────────
# Запуск проектов (PTY-based)
# ──────────────────────────────────────

def _cmd_for_file(filename: str, file_path: str) -> list[str]:
    """Определяет команду запуска по расширению файла."""
    shell = os.environ.get("SHELL", "sh")
    if filename.endswith(".py"):
        return ["python3", file_path]
    elif filename.endswith(".sh"):
        return [shell, file_path]
    elif filename.endswith(".js"):
        return ["node", file_path]
    return ["python3", file_path]


async def _launch_pty(message: Message, user_id: int, chat_id: int,
                       cmd: list[str], cwd: str, label: str = "▶️", desc: str = "") -> bool:
    """Запускает PTY-процесс и начинает стриминг. Возвращает True если запущен."""
    try:
        start_pty(user_id, chat_id, cmd, cwd, label=desc or label)
    except FileNotFoundError:
        await message.answer(f"⚠️ Команда не найдена: <code>{cmd[0]}</code>", parse_mode="HTML")
        return False
    except Exception as e:
        await message.answer(f"⚠️ Ошибка запуска: {e}", parse_mode="HTML")
        return False

    # Показываем что запущено
    if desc:
        await message.answer(f"{label} <b>{desc}</b>", parse_mode="HTML")
        await asyncio.sleep(0.3)
    asyncio.create_task(stream_pty(message, user_id, label))
    return True


# ── ▶️ Запустить ──

@router.message(StateFilter(VibeMode.coding), F.text == "▶️ Запустить")
async def vibe_run_prompt(message: Message, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await message.answer("Нет активного проекта.", reply_markup=vibe_menu())
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await message.answer("Проект не найден.", reply_markup=vibe_menu())
        return

    root = Path(project.path)
    py_files = []
    for fpath in sorted(root.rglob("*.py")):
        py_files.append(str(fpath.relative_to(root)))
    for fpath in sorted(root.rglob("*.sh")):
        py_files.append(str(fpath.relative_to(root)))

    await message.answer("▶️ Какой файл запустить?", reply_markup=vibe_run_inline(py_files))


# ── ⏹ Остановить ──

@router.callback_query(F.data == "vibe_stop_process")
async def vibe_stop_process_cb(callback: CallbackQuery):
    user_id = callback.from_user.id
    session = get_pty_session(user_id)
    if session and not session.finished:
        kill_pty(user_id)
        await callback.answer("Процесс остановлен.")
    else:
        await callback.answer("Нет активного процесса.")


@router.message(F.text == "/stop")
async def cmd_stop(message: Message, state: FSMContext):
    user_id = message.from_user.id
    session = get_pty_session(user_id)
    if session and not session.finished:
        kill_pty(user_id)
        await message.answer("⏹ Процесс остановлен.")
    else:
        await message.answer("Нет активного процесса.")


@router.message(F.text == "/ps", StateFilter(VibeMode.coding, TerminalMode.active, InteractiveSession.active))
async def cmd_ps(message: Message, session: AsyncSession | None, state: FSMContext):
    """Показать все запущенные процессы."""
    from services.vibe import _pty_sessions, list_active_pty
    active = list_active_pty()
    if not active:
        # Проверим устаревшие
        stale = [s for s in _pty_sessions.values() if s.finished]
        if stale:
            code = stale[0].exit_code
            await message.answer(f"⚡ Нет активных процессов.\nПоследний: завершён с кодом {code}")
        else:
            await message.answer("⚡ Нет активных процессов.")
        return

    now = asyncio.get_event_loop().time()
    lines = ["⚡ <b>Активные процессы:</b>"]
    for s in active:
        elapsed = int(now - s.start_time) if s.start_time else "?"
        cmd_str = s.label or " ".join(s.process.args) if s.process and s.process.args else "?"
        if len(cmd_str) > 60:
            cmd_str = cmd_str[:57] + "..."
        mode = "⌨ интеракт" if s.interactive else "▶ запущен"
        lines.append(f"• PID {s.process.pid} — {mode} ({elapsed}с)\n  <code>{cmd_str}</code>")

    lines.append(f"\n<code>/stop</code> или кнопка ⏹ для остановки")
    await message.answer("\n".join(lines), parse_mode="HTML")


# ──────────────────────────────────────
# 💻 Терминал (PTY, интерактивный)
# ──────────────────────────────────────

@router.message(StateFilter(VibeMode.coding), F.text == "💻 Терминал")
async def vibe_terminal_button(message: Message, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await message.answer("Нет активного проекта.", reply_markup=vibe_menu())
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await message.answer("Проект не найден.", reply_markup=vibe_menu())
        return

    await state.set_state(TerminalMode.active)
    await state.update_data(terminal_project_path=project.path)
    await message.answer(
        f"💻 <b>Терминал</b> — папка <code>{Path(project.path).name}</code>\n\n"
        f"Вводи команды. Для интерактивных программ (python, nano, калькуляторы) "
        f"бот войдёт в интерактивный режим — твои сообщения пойдут в stdin процесса.",
        parse_mode="HTML",
        reply_markup=terminal_menu()
    )


@router.callback_query(F.data == "vibe_terminal_start")
async def vibe_terminal_start_cb(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await callback.answer("Нет активного проекта.", show_alert=True)
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await callback.answer("Проект не найден.", show_alert=True)
        return

    await state.set_state(TerminalMode.active)
    await state.update_data(terminal_project_path=project.path)
    await callback.message.answer(
        f"💻 <b>Терминал</b> — папка <code>{Path(project.path).name}</code>\n\n"
        f"Вводи команды. Для интерактивных программ (python, nano, калькуляторы) "
        f"бот войдёт в интерактивный режим — твои сообщения пойдут в stdin процесса.",
        parse_mode="HTML",
        reply_markup=terminal_menu()
    )
    await callback.message.delete()
    await callback.answer()


@router.message(StateFilter(TerminalMode.active), F.text == "⌛ Активные")
@router.message(StateFilter(VibeMode.coding), F.text == "⌛ Активные")
async def show_active_processes(message: Message, state: FSMContext):
    await cmd_ps(message, None, state)


@router.message(StateFilter(TerminalMode.active), F.text == "📁 Дерево файлов")
async def terminal_show_tree(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    project_path = data.get("terminal_project_path")
    if not project_path:
        await message.answer("Нет активного проекта.")
        return
    tree = get_project_tree(project_path)
    await message.answer(f"<pre>{tree}</pre>", parse_mode="HTML")


@router.message(StateFilter(TerminalMode.active), F.text == "🚪 Выйти из терминала")
async def terminal_exit(message: Message, state: FSMContext):
    kill_pty(message.from_user.id)
    await state.clear()
    await state.set_state(VibeMode.coding)
    await message.answer("Вышел из терминала.", reply_markup=vibe_coding_menu())


@router.message(StateFilter(TerminalMode.active), F.text)
async def terminal_execute(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    project_path = data.get("terminal_project_path")
    if not project_path:
        await message.answer("Нет активного проекта. Выйди и зайди заново.")
        return

    cmd_text = message.text.strip()
    if not cmd_text:
        return

    # Если уже есть живой PTY-процесс — форвардим stdin
    existing = get_pty_session(message.from_user.id)
    if existing and not existing.finished:
        write_pty(message.from_user.id, cmd_text + "\n")
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    # Определяем, интерактивная ли программа
    interactive_progs = {"python", "python3", "node", "bash", "sh", "nano", "vim",
                         "vi", "less", "more", "htop", "top", "irb", "ipython"}
    first_word = cmd_text.split()[0] if cmd_text.split() else ""

    cmd = [os.environ.get("SHELL", "sh"), "-c", cmd_text]

    # Если это интерактивная программа — запускаем в PTY и переходим в интерактивный режим
    if first_word in interactive_progs:
        launched = await _launch_pty(
            message, message.from_user.id, message.chat.id,
            cmd, project_path, label="💻", desc=cmd_text
        )
        if launched:
            await state.set_state(InteractiveSession.active)
            await state.update_data(interactive_project_path=project_path)
            await message.answer(
                "⌨️ <b>Интерактивный режим</b> — все сообщения идут в stdin процесса.\n"
                "Кнопки внизу: Enter, Ctrl+C, Остановить, Выйти.",
                parse_mode="HTML",
                reply_markup=interactive_menu()
            )
    else:
        await _launch_pty(
            message, message.from_user.id, message.chat.id,
            cmd, project_path, label="💻", desc=cmd_text
        )


# ──────────────────────────────────────
# Интерактивный режим (stdin → PTY)
# ──────────────────────────────────────

@router.message(StateFilter(InteractiveSession.active), F.text == "↩ Enter")
async def interactive_enter(message: Message, state: FSMContext):
    write_pty(message.from_user.id, "\n")
    await message.delete()


@router.message(StateFilter(InteractiveSession.active), F.text == "⏮ Ctrl+C")
async def interactive_ctrl_c(message: Message, state: FSMContext):
    from services.vibe import signal_pty
    signal_pty(message.from_user.id, signal.SIGINT)
    await message.answer("⏮ Отправлен Ctrl+C (SIGINT)")
    await message.delete()


@router.message(StateFilter(InteractiveSession.active), F.text == "⏹ Остановить")
async def interactive_stop(message: Message, state: FSMContext):
    kill_pty(message.from_user.id)
    await state.set_state(TerminalMode.active)
    await message.answer("⏹ Процесс остановлен.", reply_markup=terminal_menu())


@router.message(StateFilter(InteractiveSession.active), F.text == "🚪 Выйти")
async def interactive_exit(message: Message, state: FSMContext):
    kill_pty(message.from_user.id)
    await state.clear()
    await state.set_state(VibeMode.coding)
    await message.answer("Вышел из интерактивного режима.", reply_markup=vibe_coding_menu())


@router.message(StateFilter(InteractiveSession.active), F.text == "⌛ Активные")
async def interactive_active(message: Message, state: FSMContext):
    await cmd_ps(message, None, state)


@router.message(StateFilter(InteractiveSession.active), F.text)
async def interactive_forward_stdin(message: Message, session: AsyncSession, state: FSMContext):
    """Все остальные сообщения в интерактивном режиме идут в stdin процесса."""
    wrote = write_pty(message.from_user.id, message.text + "\n")
    await message.delete()
    if not wrote:
        await state.set_state(TerminalMode.active)
        await message.answer("Процесс завершился.", reply_markup=terminal_menu())

@router.message(StateFilter(VibeMode.coding), F.text)
async def vibe_chat(message: Message, session: AsyncSession, state: FSMContext):
    VIBE_MENU_TEXTS = {
        "📁 Дерево файлов", "📤 Скачать проект", "📂 Файлы",
        "▶️ Запустить", "💻 Терминал", "⌛ Активные",
        "🗑️ Удалить проект", "🚪 Выйти из режима",
        "🔙 Назад", "❌ Отмена",
    }
    if message.text in VIBE_MENU_TEXTS:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    # Проверяем провайдера
    provider = await get_active_provider(session, user.id)
    if not provider:
        await message.answer(
            "У тебя нет активного провайдера.\n"
            "Зайди в ⚙️ Провайдеры и добавь один.",
            reply_markup=vibe_coding_menu()
        )
        return

    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await state.clear()
        await message.answer("Нет активного проекта.", reply_markup=vibe_menu())
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        await state.clear()
        await message.answer("Проект не найден.", reply_markup=vibe_menu())
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    # История вайб-сессии
    history = load_history(vibe)

    # Строим системный промпт с текущим деревом файлов
    system_prompt = build_system_prompt(project)

    # Собираем messages для AI
    ai_messages = [{"role": "system", "content": system_prompt}]
    ai_messages.extend(history)
    ai_messages.append({"role": "user", "content": message.text})

    # Запрос к AI со стримингом
    from services.multimodal import send_vision_request_stream
    api_key = provider.get_api_key() if hasattr(provider, 'get_api_key') else provider.api_key

    # Создаём асинхронный генератор для stream_and_display
    async def _vibe_stream():
        async for chunk in send_vision_request_stream(
            provider_base_url=provider.base_url,
            provider_api_key=api_key,
            model=provider.model,
            system_prompt="",
            messages=ai_messages,
            temperature=provider.temperature,
        ):
            yield chunk

    raw_reply, _ = await stream_and_display(message, _vibe_stream(), show_reasoning=is_reasoning_enabled(user))

    # Если ответ — ошибка, не парсим файлы
    if raw_reply.startswith("⚠️"):
        await message.answer(raw_reply, reply_markup=vibe_coding_menu())
        return

    # Парсим ответ — записываем файлы в папку проекта
    parsed_text, created_files = parse_ai_response(raw_reply, project.path)

    # Обновляем историю
    history.append({"role": "user", "content": message.text})
    history.append({"role": "assistant", "content": raw_reply})
    await save_history(session, vibe, history)

    # Если создали файлы — показываем дерево
    if created_files:
        tree = get_project_tree(project.path)
        parsed_text += f"\n\n📂 Текущая структура:\n<pre>{tree}</pre>"

    # stream_and_display уже отправил первый чанк. Отправляем остаток с задержкой.
    html_reply = markdown_to_html(parsed_text)
    first_chunk = html_reply[:4000]
    remaining = html_reply[len(first_chunk):]
    if remaining:
        await async_send_chunks(message, remaining, delay=0.4, parse_mode="HTML", reply_markup=vibe_coding_menu())

    # Если созданы файлы — показываем inline-кнопки для быстрого скачивания
    if created_files:
        download_buttons = _file_download_buttons(project.path, created_files)
        if download_buttons:
            await message.answer(
                "📄 <i>Созданные файлы (нажми чтобы скачать):</i>",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=download_buttons)
            )


# ──────────────────────────────────────
# Inline-кнопки для скачивания созданных файлов
# ──────────────────────────────────────

# Временный маппинг id → (project_path, filename) для callback_data
_dl_registry: dict[int, tuple[str, str]] = {}
_dl_counter = 0


def _file_download_buttons(project_path: str, files: list[str]) -> list[list[InlineKeyboardButton]]:
    """Создаёт inline-кнопки для скачивания файлов. Возвращает список рядов."""
    global _dl_counter
    buttons = []
    for fname in files:
        full_path = os.path.join(project_path, fname)
        if os.path.isfile(full_path) and os.path.getsize(full_path) <= 50 * 1024 * 1024:
            _dl_counter += 1
            fid = _dl_counter
            _dl_registry[fid] = (project_path, fname)
            buttons.append([InlineKeyboardButton(
                text=f"📥 {fname[:40]}{'…' if len(fname) > 40 else ''}",
                callback_data=f"vdl:{fid}"
            )])
    # Группируем по 2 кнопки в ряд
    rows = []
    for i in range(0, len(buttons), 2):
        rows.append(buttons[i:i+2])
    return rows


@router.callback_query(F.data.startswith("vdl:"))
async def vibe_download_file(callback: CallbackQuery):
    fid = int(callback.data.split(":")[1])
    entry = _dl_registry.pop(fid, None)
    if not entry:
        await callback.answer("Файл больше не доступен для скачивания.", show_alert=True)
        return

    project_path, fname = entry
    full_path = os.path.join(project_path, fname)
    if not os.path.isfile(full_path):
        await callback.answer("Файл не найден (возможно, удалён).", show_alert=True)
        return

    await callback.answer(f"Отправляю {fname}...")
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
        await message.answer("⚠️ Не удалось обработать файл.")
        return

    # Имя проекта из имени файла
    project_name = file_name.replace('.zip', '').strip() or "imported_project"
    project_path = create_project_dir(user.id, project_name)

    # Сохраняем zip во временный файл и распаковываем
    tmp = tempfile.NamedTemporaryFile(suffix='.zip', delete=False)
    tmp.write(content)
    tmp.close()

    try:
        extracted = unzip_to_project(tmp.path, str(project_path))
    except Exception as e:
        await message.answer(f"⚠️ Ошибка при распаковке: {e}")
        return
    finally:
        os.unlink(tmp.name)

    # Сохраняем в БД
    project = Project(
        user_id=user.id,
        name=project_name,
        description=f"Импортировано из {file_name}",
        path=str(project_path),
    )
    session.add(project)
    await session.flush()

    # Переключаем вайб-сессию
    vibe = await get_vibe_session(session, user.id)
    if vibe:
        vibe.project_id = project.id
        vibe.history_json = "[]"
    else:
        vibe = VibeSession(user_id=user.id, project_id=project.id, history_json="[]")
        session.add(vibe)

    await session.commit()
    await state.set_state(VibeMode.coding)

    tree = get_project_tree(str(project_path))
    await message.answer(
        f"✅ Проект <b>{project_name}</b> импортирован!\n"
        f"Распаковано файлов: {len(extracted)}\n\n"
        f"<pre>{tree}</pre>",
        parse_mode="HTML",
        reply_markup=vibe_coding_menu()
    )


async def vibe_upload_file_to_project(message: Message, session: AsyncSession, state: FSMContext):
    """Помещает присланный файл в папку активного проекта."""
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        return

    doc = message.document
    file_name = doc.file_name or "uploaded_file"
    target_path = Path(project.path) / file_name

    from services.multimodal import read_document_content
    file_type, content = await read_document_content(message.bot, doc)

    if file_type == 'text':
        target_path.write_text(content, encoding='utf-8')
        await message.answer(
            f"📄 Файл <code>{file_name}</code> сохранён в проект.\n"
            f"Теперь можешь описать что с ним делать.",
            parse_mode="HTML",
            reply_markup=vibe_coding_menu()
        )
    elif file_type == 'image':
        # Сохраняем изображение
        _, b64 = content.split('|', 1)
        import base64
        img_bytes = base64.b64decode(b64)
        target_path.write_bytes(img_bytes)
        await message.answer(
            f"🖼️ Изображение <code>{file_name}</code> сохранено в проект.",
            parse_mode="HTML",
            reply_markup=vibe_coding_menu()
        )
    else:
        await message.answer(
            f"Файл <code>{file_name}</code> получен. "
            f"Укажи что с ним нужно сделать.",
            parse_mode="HTML",
            reply_markup=vibe_coding_menu()
        )
