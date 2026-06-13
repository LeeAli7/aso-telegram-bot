"""Хендлеры управления сессиями."""

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.filters import Command
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import logging

from database.models import Provider, ChatSession
from states.session import SessionRename
from keyboards.menus import sessions_list_inline, chat_menu
from handlers.common import get_or_create_user
from services.session_service import (
    get_or_create_active_session,
    set_active_session,
    get_user_sessions,
    get_session_messages,
    auto_name_session,
    create_new_session,
    delete_session,
    rename_session,
)

logger = logging.getLogger(__name__)
router = Router()


async def get_active_provider(session: AsyncSession, user_id: int) -> Provider | None:
    result = await session.execute(
        select(Provider).where(
            Provider.user_id == user_id,
            Provider.is_active == True
        )
    )
    return result.scalar_one_or_none()


@router.message(F.text.in_({"Сессии", "Sessions"}))
async def list_sessions(message: Message, session: AsyncSession):
    """Показать список сессий."""
    try:
        user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
        provider = await get_active_provider(session, user.id)
        if not provider:
            await message.answer("Сначала добавь провайдера в ☁️ Провайдеры.")
            return

        user_sessions, total_pages = await get_user_sessions(session, user.id, provider.id, page=1)
        if not user_sessions:
            await message.answer("У тебя пока нет сессий.", reply_markup=chat_menu(user.language))
            return

        await message.answer(
            "<b>Твои сессии:</b>\nВыбери, чтобы переключиться:",
            parse_mode="HTML",
            reply_markup=sessions_list_inline(user_sessions, page=1, total_pages=total_pages)
        )
    except Exception as e:
        logger.exception("list_sessions error")
        await message.answer(f"⚠️ Ошибка: {e}")


@router.callback_query(F.data.startswith("session_select:"))
async def select_session(callback: CallbackQuery, session: AsyncSession):
    """Переключиться на сессию — обновить список с отметкой активной."""
    try:
        session_id = int(callback.data.split(":")[1])
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
        provider = await get_active_provider(session, user.id)
        if not provider:
            await callback.answer("Нет активного провайдера", show_alert=True)
            return

        target = await set_active_session(session, user.id, provider.id, session_id)

        # Определяем текущую страницу из кнопки навигации
        page = 1
        if callback.message and callback.message.reply_markup:
            for row in callback.message.reply_markup.inline_keyboard:
                for btn in row:
                    if btn.callback_data == "session_noop" and "/" in btn.text:
                        try:
                            page = int(btn.text.split("/")[0])
                        except (ValueError, IndexError):
                            pass
                        break

        # Перерисовываем список
        sessions, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)
        if page > total_pages:
            page = total_pages
            sessions, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)

        try:
            await callback.message.edit_text(
                f"✅ Переключено на: <b>{target.name}</b>\n<b>Твои сессии:</b>",
                parse_mode="HTML",
                reply_markup=sessions_list_inline(sessions, page=page, total_pages=total_pages)
            )
        except Exception:
            # Если edit не сработал (сообщение старше 48ч) — шлём новое
            await callback.message.answer(
                f"✅ Переключено на сессию: <b>{target.name}</b>",
                parse_mode="HTML"
            )

        await callback.answer(f"Сессия: {target.name}")
    except ValueError as e:
        await callback.answer(str(e), show_alert=True)
    except Exception as e:
        logger.exception("select_session error")
        await callback.answer("⚠️ Ошибка", show_alert=True)


@router.callback_query(F.data == "session_new")
async def new_session_callback(callback: CallbackQuery, session: AsyncSession):
    """Создать новую сессию — обновить список."""
    try:
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
        provider = await get_active_provider(session, user.id)
        if not provider:
            await callback.answer("Нет активного провайдера", show_alert=True)
            return

        new_s = await create_new_session(session, user.id, provider.id)

        # Обновляем список
        sessions, total_pages = await get_user_sessions(session, user.id, provider.id, page=1)

        await callback.message.edit_text(
            f"✅ Создана: <b>{new_s.name}</b>\n<b>Твои сессии:</b>",
            parse_mode="HTML",
            reply_markup=sessions_list_inline(sessions, page=1, total_pages=total_pages)
        )
        await callback.answer("Новая сессия создана")
    except Exception as e:
        logger.exception("new_session_callback error")
        await callback.answer("⚠️ Ошибка", show_alert=True)


@router.callback_query(F.data.startswith("session_page:"))
async def session_page(callback: CallbackQuery, session: AsyncSession):
    """Пагинация по сессиям."""
    try:
        page = int(callback.data.split(":")[1])
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
        provider = await get_active_provider(session, user.id)
        if not provider:
            await callback.answer("Нет активного провайдера", show_alert=True)
            return

        user_sessions, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)
        await callback.message.edit_text(
            "<b>Твои сессии:</b>",
            parse_mode="HTML",
            reply_markup=sessions_list_inline(user_sessions, page=page, total_pages=total_pages)
        )
        await callback.answer()
    except Exception as e:
        logger.exception("session_page error")
        await callback.answer("⚠️ Ошибка", show_alert=True)


@router.callback_query(F.data == "session_noop")
async def session_noop(callback: CallbackQuery):
    await callback.answer()


@router.callback_query(F.data == "session_back")
async def session_back(callback: CallbackQuery):
    """Закрыть список сессий."""
    try:
        await callback.message.delete()
    except Exception:
        try:
            await callback.message.edit_text("Готово.")
        except Exception:
            pass
    await callback.answer()


# ── /rename command ──




@router.callback_query(F.data.startswith("session_rename:"))
async def rename_session_start(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Начать переименование — запросить новое название."""
    try:
        session_id = int(callback.data.split(":")[1])
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)

        chat_session = await session.get(ChatSession, session_id)
        if chat_session is None:
            await callback.answer("Сессия не найдена", show_alert=True)
            return
        if chat_session.user_id != user.id:
            await callback.answer("Это не твоя сессия", show_alert=True)
            return

        # Сохраняем предыдущий FSM стейт (например ChatMode.active),
        # чтобы восстановить его после переименования
        previous_state = await state.get_state()
        await state.set_state(SessionRename.waiting_for_name)
        await state.update_data(rename_session_id=session_id, previous_state=previous_state)

        await callback.message.edit_text(
            f"✏️ <b>Переименовать сессию</b>\n\n"
            f"Текущее название: <b>{chat_session.name}</b>\n\n"
            f"👇 <b>Просто напиши новое название</b>",
            parse_mode="HTML"
        )
        await callback.answer()
    except Exception as e:
        logger.exception("rename_session_start error")
        await callback.answer("⚠️ Ошибка", show_alert=True)


@router.message(SessionRename.waiting_for_name)
async def rename_session_finish(message: Message, session: AsyncSession, state: FSMContext):
    """Получить новое название и переименовать."""
    try:
        data = await state.get_data()
        session_id = data.get("rename_session_id")
        if not session_id:
            await message.answer("⚠️ Что-то пошло не так. Попробуй еще раз.")
            await state.clear()
            return

        new_name = message.text.strip()
        if not new_name:
            await message.answer("⚠️ Название не может быть пустым. Напиши название:")
            return

        user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
        result = await rename_session(session, session_id, user.id, new_name)
        if result:
            await message.answer(
                f"✅ Сессия переименована: <b>{result.name}</b>",
                parse_mode="HTML"
            )
        else:
            await message.answer("⚠️ Не удалось переименовать.")

        # Восстанавливаем предыдущий FSM стейт (например ChatMode.active)
        data = await state.get_data()
        previous_state = data.get("previous_state")
        if previous_state:
            await state.set_state(previous_state)
        else:
            await state.clear()
    except Exception as e:
        logger.exception("rename_session_finish error")
        await message.answer(f"⚠️ Ошибка: {e}")
        # При ошибке тоже пытаемся восстановить стейт, если был
        data = await state.get_data()
        previous_state = data.get("previous_state")
        if previous_state:
            await state.set_state(previous_state)
        else:
            await state.clear()

@router.callback_query(F.data.startswith("session_delete:"))
async def delete_session_callback(callback: CallbackQuery, session: AsyncSession):
    """Удалить сессию."""
    try:
        session_id = int(callback.data.split(":")[1])
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
        provider = await get_active_provider(session, user.id)
        if not provider:
            await callback.answer("Нет активного провайдера", show_alert=True)
            return

        chat_session = await session.get(ChatSession, session_id)
        if chat_session is None:
            await callback.answer("Сессия не найдена", show_alert=True)
            return
        if chat_session.user_id != user.id:
            await callback.answer("Это не твоя сессия", show_alert=True)
            return

        name = chat_session.name
        await delete_session(session, session_id, user.id)

        sessions, total_pages = await get_user_sessions(session, user.id, provider.id, page=1)
        if sessions:
            await callback.message.edit_text(
                f"🗑 Удалена: <b>{name}</b>\n<b>Твои сессии:</b>",
                parse_mode="HTML",
                reply_markup=sessions_list_inline(sessions, page=1, total_pages=total_pages)
            )
        else:
            await callback.message.edit_text("🗑 Сессия удалена.")
        await callback.answer("Сессия удалена")
    except ValueError as e:
        await callback.answer(str(e), show_alert=True)
    except Exception as e:
        logger.exception("delete_session_callback error")
        await callback.answer("\u26a0\ufe0f Ошибка", show_alert=True)


@router.message(Command("rename"))
async def cmd_rename(message: Message, session: AsyncSession):
    """Переименовать текущую сессию.
    Использование: /rename Новое название"""
    try:
        name = message.text.replace("/rename", "", 1).strip()
        if not name:
            await message.answer(
                "⚠️ Используй: <code>/rename Новое название</code>",
                parse_mode="HTML"
            )
            return

        user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
        provider = await get_active_provider(session, user.id)
        if not provider:
            await message.answer("Сначала добавь провайдера.")
            return

        chat_session = await get_or_create_active_session(session, user.id, provider.id)
        result = await rename_session(session, chat_session.id, user.id, name)
        if result:
            await message.answer(
                f"✅ Сессия переименована: <b>{result.name}</b>",
                parse_mode="HTML"
            )
        else:
            await message.answer("⚠️ Не удалось переименовать.")
    except Exception as e:
        logger.exception("cmd_rename error")
        await message.answer(f"⚠️ Ошибка: {e}")
