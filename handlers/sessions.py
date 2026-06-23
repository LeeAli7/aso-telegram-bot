"""Хендлеры управления сессиями."""

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.filters import Command
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import logging

from database.models import Provider, ChatSession
from states.session import SessionRename
from keyboards.menus import sessions_list_inline, session_delete_confirm_inline, chat_menu
from handlers.common import get_or_create_user
from services.translations import tr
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


PAGE_SIZE = 5


async def get_active_provider(session: AsyncSession, user_id: int) -> Provider | None:
    # Сначала ищем собственного провайдера пользователя
    result = await session.execute(
        select(Provider).where(
            Provider.user_id == user_id,
            Provider.is_active == True
        )
    )
    provider = result.scalar_one_or_none()
    if provider:
        return provider
    # Если нет — проверяем активный системный провайдер
    result = await session.execute(
        select(Provider).where(
            Provider.is_system == True,
            Provider.is_active == True
        )
    )
    return result.scalar_one_or_none()


async def _active_session_page(session: AsyncSession, user_id: int, provider_id: int) -> int:
    """Определяет страницу, на которой находится активная сессия.
    Сортировка: is_active DESC, updated_at DESC → активная всегда первая (страница 1)."""
    try:
        active = await get_or_create_active_session(session, user_id, provider_id)
        # Подсчитываем сессии, идущие перед активной (их нет — активная первая)
        count_before = await session.execute(
            select(func.count(ChatSession.id)).where(
                ChatSession.user_id == user_id,
                ChatSession.provider_id == provider_id,
                ChatSession.is_active == True,
                ChatSession.updated_at > active.updated_at,
            )
        )
        position = count_before.scalar() or 0
        return (position // PAGE_SIZE) + 1
    except Exception:
        return 1


@router.message(F.text.in_({"Сессии", "Sessions"}))
async def list_sessions(message: Message, session: AsyncSession):
    """Показать список сессий."""
    try:
        user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
        provider = await get_active_provider(session, user.id)
        if not provider:
            await message.answer(tr(user, "no_provider_sessions"))
            return

        user_sessions, total_pages = await get_user_sessions(session, user.id, provider.id, page=1)
        if not user_sessions:
            await message.answer(tr(user, "no_sessions"), reply_markup=chat_menu(user.language))
            return

        active_session = await get_or_create_active_session(session, user.id, provider.id)
        default_page = await _active_session_page(session, user.id, provider.id)
        if default_page > total_pages:
            default_page = total_pages
        await message.answer(
            tr(user, "sessions_title"),
            parse_mode="HTML",
            reply_markup=sessions_list_inline(user_sessions, active_id=active_session.id, page=default_page, total_pages=total_pages)
        )
    except Exception as e:
        logger.exception("list_sessions error")
        await message.answer(f" {e}")


@router.callback_query(F.data.startswith("session_switch:"))
async def switch_session(callback: CallbackQuery, session: AsyncSession):
    """Переключиться на сессию из списка. callback_data: session_switch:{id}:{page}"""
    try:
        parts = callback.data.split(":")
        session_id = int(parts[1])
        page = int(parts[2]) if len(parts) > 2 else 1

        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
        provider = await get_active_provider(session, user.id)
        if not provider:
            await callback.answer(tr(user, "no_active_provider"), show_alert=True)
            return

        target = await set_active_session(session, user.id, provider.id, session_id)

        # Перерисовываем список на той же странице
        sessions_list, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)
        if page > total_pages:
            page = total_pages
            sessions_list, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)

        try:
            await callback.message.edit_text(
                tr(user, "session_switched", name=target.name),
                parse_mode="HTML",
                reply_markup=sessions_list_inline(sessions_list, active_id=target.id, page=page, total_pages=total_pages)
            )
        except Exception:
            await callback.message.answer(f"<b>{target.name}</b>", parse_mode="HTML")

        await callback.answer(tr(user, "session_select_toast", name=target.name))
    except ValueError:
        await callback.answer("Invalid session", show_alert=True)
    except Exception as e:
        logger.exception("switch_session error")
        await callback.answer(tr(user, "error", error=""), show_alert=True)


@router.callback_query(F.data.startswith("session_select:"))
async def select_session(callback: CallbackQuery, session: AsyncSession):
    """Fallback для старых inline-кнопок (session_select:ID)."""
    try:
        session_id = int(callback.data.split(":")[1])
        page = 1
        # Пробуем определить текущую страницу из навигации
        if callback.message and callback.message.reply_markup:
            for row in callback.message.reply_markup.inline_keyboard:
                for btn in row:
                    if btn.callback_data == "session_noop" and "/" in btn.text:
                        try:
                            page = int(btn.text.split("/")[0])
                        except (ValueError, IndexError):
                            pass
                        break

        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
        provider = await get_active_provider(session, user.id)
        if not provider:
            await callback.answer(tr(user, "no_active_provider"), show_alert=True)
            return

        target = await set_active_session(session, user.id, provider.id, session_id)

        sessions_list, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)
        if page > total_pages:
            page = total_pages
            sessions_list, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)

        try:
            await callback.message.edit_text(
                tr(user, "session_switched", name=target.name),
                parse_mode="HTML",
                reply_markup=sessions_list_inline(sessions_list, active_id=target.id, page=page, total_pages=total_pages)
            )
        except Exception:
            await callback.message.answer(f"<b>{target.name}</b>", parse_mode="HTML")

        await callback.answer(tr(user, "session_select_toast", name=target.name))
    except ValueError as e:
        await callback.answer(str(e), show_alert=True)
    except Exception as e:
        logger.exception("select_session error")
        await callback.answer(tr(user, "error", error=""), show_alert=True)


@router.callback_query(F.data == "session_new")
async def new_session_callback(callback: CallbackQuery, session: AsyncSession):
    """Создать новую сессию — обновить список."""
    try:
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
        provider = await get_active_provider(session, user.id)
        if not provider:
            await callback.answer(tr(user, "no_active_provider"), show_alert=True)
            return

        new_s = await create_new_session(session, user.id, provider.id)

        sessions_list, total_pages = await get_user_sessions(session, user.id, provider.id, page=1)

        await callback.message.edit_text(
            tr(user, "session_created", name=new_s.name),
            parse_mode="HTML",
            reply_markup=sessions_list_inline(sessions_list, active_id=new_s.id, page=1, total_pages=total_pages)
        )
        await callback.answer(tr(user, "session_created_toast"))
    except Exception as e:
        logger.exception("new_session_callback error")
        await callback.answer(tr(user, "error", error=""), show_alert=True)


@router.callback_query(F.data.startswith("session_page:"))
async def session_page(callback: CallbackQuery, session: AsyncSession):
    """Пагинация по сессиям."""
    try:
        page = int(callback.data.split(":")[1])
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
        provider = await get_active_provider(session, user.id)
        if not provider:
            await callback.answer(tr(user, "no_active_provider"), show_alert=True)
            return

        user_sessions_list, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)
        active_session = await get_or_create_active_session(session, user.id, provider.id)
        await callback.message.edit_text(
            tr(user, "sessions_title"),
            parse_mode="HTML",
            reply_markup=sessions_list_inline(user_sessions_list, active_id=active_session.id, page=page, total_pages=total_pages)
        )
        await callback.answer()
    except Exception as e:
        logger.exception("session_page error")
        await callback.answer(tr(user, "error", error=""), show_alert=True)


@router.callback_query(F.data == "session_noop")
async def session_noop(callback: CallbackQuery):
    await callback.answer()


@router.callback_query(F.data == "session_back")
async def session_back(callback: CallbackQuery, session: AsyncSession):
    """Закрыть список сессий."""
    try:
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    except Exception:
        user = callback.from_user
    try:
        await callback.message.delete()
    except Exception:
        try:
            await callback.message.edit_text(tr(user, "ready"))
        except Exception:
            pass
    await callback.answer()


@router.callback_query(F.data.startswith("session_rename:"))
async def rename_session_start(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Начать переименование — запросить новое название."""
    try:
        session_id = int(callback.data.split(":")[1])
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)

        chat_session = await session.get(ChatSession, session_id)
        if chat_session is None:
            await callback.answer(tr(user, "session_not_found"), show_alert=True)
            return
        if chat_session.user_id != user.id:
            await callback.answer(tr(user, "session_not_yours"), show_alert=True)
            return

        previous_state = await state.get_state()
        await state.set_state(SessionRename.waiting_for_name)
        await state.update_data(rename_session_id=session_id, previous_state=previous_state)

        await callback.message.edit_text(
            tr(user, "session_rename_title", name=chat_session.name),
            parse_mode="HTML"
        )
        await callback.answer()
    except Exception as e:
        logger.exception("rename_session_start error")
        await callback.answer(tr(user, "error", error=""), show_alert=True)


@router.message(SessionRename.waiting_for_name)
async def rename_session_finish(message: Message, session: AsyncSession, state: FSMContext):
    """Получить новое название и переименовать."""
    try:
        data = await state.get_data()
        session_id = data.get("rename_session_id")
        user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
        if not session_id:
            await message.answer(tr(user, "session_something_wrong"))
            await state.clear()
            return

        new_name = message.text.strip()
        if not new_name:
            await message.answer(tr(user, "session_empty_name"))
            return

        result = await rename_session(session, session_id, user.id, new_name)
        if result:
            await message.answer(
                tr(user, "session_renamed", name=result.name),
                parse_mode="HTML"
            )
        else:
            await message.answer(tr(user, "session_rename_failed"))
            await state.clear()
            return

        # Показываем обновлённый список сессий
        provider = await get_active_provider(session, user.id)
        if provider:
            sessions_list, total_pages = await get_user_sessions(session, user.id, provider.id, page=1)
            if sessions_list:
                active_session = await get_or_create_active_session(session, user.id, provider.id)
                await message.answer(
                    tr(user, "sessions_title"),
                    parse_mode="HTML",
                    reply_markup=sessions_list_inline(sessions_list, active_id=active_session.id, page=1, total_pages=total_pages)
                )

        # Восстанавливаем предыдущий FSM стейт
        data = await state.get_data()
        previous_state = data.get("previous_state")
        if previous_state:
            await state.set_state(previous_state)
        else:
            await state.clear()
    except Exception as e:
        logger.exception("rename_session_finish error")
        try:
            await message.answer(f" {e}")
        except Exception:
            pass
        data = await state.get_data()
        previous_state = data.get("previous_state")
        if previous_state:
            await state.set_state(previous_state)
        else:
            await state.clear()


@router.callback_query(F.data.startswith("session_delete:"))
async def delete_session_confirm_step(callback: CallbackQuery, session: AsyncSession):
    """Показать подтверждение удаления сессии ( → подтверждение)."""
    try:
        session_id = int(callback.data.split(":")[1])
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)

        # Определяем текущую страницу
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

        chat_session = await session.get(ChatSession, session_id)
        if chat_session is None:
            await callback.answer(tr(user, "session_not_found"), show_alert=True)
            return
        if chat_session.user_id != user.id:
            await callback.answer(tr(user, "session_not_yours"), show_alert=True)
            return

        name = chat_session.name or "—"

        await callback.message.edit_text(
            tr(user, "session_delete_confirm_text", name=name),
            parse_mode="HTML",
            reply_markup=session_delete_confirm_inline(session_id, page, user.language),
        )
        await callback.answer()
    except ValueError:
        await callback.answer("Invalid session", show_alert=True)
    except Exception as e:
        logger.exception("delete_session_confirm_step error")
        await callback.answer(tr(user, "error", error=""), show_alert=True)


@router.callback_query(F.data.startswith("session_confirm_delete:"))
async def delete_session_handle_confirm(callback: CallbackQuery, session: AsyncSession):
    """Обработать результат подтверждения удаления."""
    try:
        parts = callback.data.split(":")
        action = parts[1]  # yes / no
        session_id = int(parts[2]) if len(parts) > 2 else 0
        page = int(parts[3]) if len(parts) > 3 else 1

        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
        provider = await get_active_provider(session, user.id)

        if action == "no":
            # Отмена — возвращаем список сессий
            if provider:
                sessions_list, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)
                if page > total_pages:
                    page = total_pages
                    sessions_list, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)
                if sessions_list:
                    active_session = await get_or_create_active_session(session, user.id, provider.id)
                    await callback.message.edit_text(
                        tr(user, "sessions_title"),
                        parse_mode="HTML",
                        reply_markup=sessions_list_inline(sessions_list, active_id=active_session.id, page=page, total_pages=total_pages)
                    )
                else:
                    await callback.message.edit_text(tr(user, "no_sessions"))
            else:
                await callback.message.edit_text(tr(user, "session_deleted_empty"))
            await callback.answer()
            return

        # action == "yes" — удаляем
        if not session_id or not provider:
            await callback.answer(tr(user, "session_not_found"), show_alert=True)
            return

        chat_session = await session.get(ChatSession, session_id)
        if chat_session is None:
            await callback.answer(tr(user, "session_not_found"), show_alert=True)
            return
        if chat_session.user_id != user.id:
            await callback.answer(tr(user, "session_not_yours"), show_alert=True)
            return

        name = chat_session.name or "—"
        await delete_session(session, session_id, user.id)

        # Если удалили последнюю на странице — откатываем
        sessions_list, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)
        if not sessions_list and page > 1:
            page -= 1
            sessions_list, total_pages = await get_user_sessions(session, user.id, provider.id, page=page)

        if sessions_list:
            active_session = await get_or_create_active_session(session, user.id, provider.id)
            await callback.message.edit_text(
                tr(user, "session_deleted", name=name),
                parse_mode="HTML",
                reply_markup=sessions_list_inline(sessions_list, active_id=active_session.id, page=page, total_pages=total_pages)
            )
        else:
            await callback.message.edit_text(tr(user, "session_deleted_empty"))

        await callback.answer(tr(user, "session_deleted_toast"))
    except ValueError:
        await callback.answer("Invalid session", show_alert=True)
    except Exception as e:
        logger.exception("delete_session_handle_confirm error")
        await callback.answer(tr(user, "error", error=""), show_alert=True)


@router.message(Command("rename"))
async def cmd_rename(message: Message, session: AsyncSession):
    """Переименовать текущую сессию."""
    try:
        user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

        name = message.text.replace("/rename", "", 1).strip()
        if not name:
            await message.answer(tr(user, "cmd_rename_usage"), parse_mode="HTML")
            return

        provider = await get_active_provider(session, user.id)
        if not provider:
            await message.answer(tr(user, "no_active_provider"))
            return

        chat_session = await get_or_create_active_session(session, user.id, provider.id)
        result = await rename_session(session, chat_session.id, user.id, name)
        if result:
            await message.answer(
                tr(user, "session_renamed", name=result.name),
                parse_mode="HTML"
            )
        else:
            await message.answer(tr(user, "session_rename_failed"))
    except Exception as e:
        logger.exception("cmd_rename error")
        await message.answer(f" {e}")
