"""Хендлеры для orchestration режимов — сравнение ответов от нескольких провайдеров."""
import asyncio
import logging
import time

from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession

from states.orchestrator import OrchestratorMode
from states.chat import ChatMode
from handlers.common import get_or_create_user
from handlers.chat import markdown_to_html
from keyboards.menus import compare_menu, chat_menu, main_menu
from database.models import User, Provider as DbProvider

logger = logging.getLogger(__name__)

router = Router(name="orchestrator")

PROVIDERS_PER_ROW = 2


async def _get_compare_providers(session: AsyncSession, user_id: int) -> list[DbProvider]:
    """Возвращает список провайдеров для сравнения (минимум 2)."""
    from sqlalchemy import select
    from database.models import Provider as DbProvider
    result = await session.execute(
        select(DbProvider).where(
            DbProvider.user_id == user_id,
        ).order_by(DbProvider.name)
    )
    return list(result.scalars().all())


def _provider_compare_keyboard(providers: list[DbProvider], selected_ids: set[int]) -> InlineKeyboardMarkup:
    """Кнопки выбора провайдеров для сравнения."""
    kb = []
    row = []
    for p in providers:
        prefix = "✅ " if p.id in selected_ids else ""
        row.append(InlineKeyboardButton(
            text=f"{prefix}{p.name}",
            callback_data=f"oc_select:{p.id}"
        ))
        if len(row) >= PROVIDERS_PER_ROW:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    go_disabled = len(selected_ids) < 2
    go_text = "🚀 Сравнить (мин. 2)" if go_disabled else "🚀 Сравнить!"
    go_cb = "oc_noop" if go_disabled else "oc_go"
    kb.append([
        InlineKeyboardButton(text="❌ Отмена", callback_data="oc_cancel"),
        InlineKeyboardButton(text=go_text, callback_data=go_cb),
    ])
    return InlineKeyboardMarkup(inline_keyboard=kb)


@router.message(F.text.in_({"Сравнить", "Compare"}))
async def orchestrator_start(message: Message, session: AsyncSession, state: FSMContext):
    """Вход в режим сравнения — выбор провайдеров."""
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    providers = await _get_compare_providers(session, user.id)

    if len(providers) < 2:
        await message.answer(
            "⚠️ Нужно минимум 2 провайдера для сравнения.\n"
            "Добавь ещё провайдера через меню провайдеров."
        )
        return

    await state.set_state(OrchestratorMode.selecting_providers)
    await state.update_data(selected_providers=set())
    await message.answer(
        "<b>Режим сравнения</b>\n\n"
        "Выбери 2+ провайдера, ответы которых хочешь сравнить.\n"
        "После выбора нажми «🚀 Сравнить!» и отправь сообщение.",
        parse_mode="HTML",
        reply_markup=_provider_compare_keyboard(providers, set())
    )


@router.callback_query(StateFilter(OrchestratorMode.selecting_providers), F.data.startswith("oc_select:"))
async def orchestrator_toggle_provider(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Отметить/снять провайдера для сравнения."""
    provider_id = int(callback.data.split(":")[1])
    data = await state.get_data()
    selected: set[int] = data.get("selected_providers", set())

    if provider_id in selected:
        selected.discard(provider_id)
    else:
        selected.add(provider_id)

    await state.update_data(selected_providers=selected)

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    providers = await _get_compare_providers(session, user.id)
    try:
        await callback.message.edit_reply_markup(
            reply_markup=_provider_compare_keyboard(providers, selected)
        )
    except Exception:
        pass
    await callback.answer()


@router.callback_query(StateFilter(OrchestratorMode.selecting_providers), F.data == "oc_go")
async def orchestrator_confirm(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Подтвердить выбор и перейти в режим сравнения."""
    data = await state.get_data()
    selected: set[int] = data.get("selected_providers", set())

    if len(selected) < 2:
        await callback.answer("Нужно минимум 2 провайдера!", show_alert=True)
        return

    from sqlalchemy import select
    from database.models import Provider as DbProvider
    result = await session.execute(
        select(DbProvider).where(DbProvider.id.in_(selected))
    )
    providers = list(result.scalars().all())

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    await state.update_data(compare_providers=providers)
    await state.set_state(OrchestratorMode.compare_active)

    names = [p.name for p in providers]
    await callback.message.edit_text(
        f"<b>Режим сравнения активен</b>\n"
        f"Провайдеры: {', '.join(f'<code>{n}</code>' for n in names)}\n\n"
        "Теперь отправь любое сообщение — оно будет отправлено всем выбранным провайдерам.\n"
        "Нажми «❌ Выйти» чтобы выключить режим.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="❌ Выйти", callback_data="oc_exit")],
            ]
        ),
    )
    await callback.message.answer(
        "⬇️ Отправь сообщение для сравнения",
        reply_markup=compare_menu(user.language),
    )
    await callback.answer()


@router.callback_query(StateFilter(OrchestratorMode.selecting_providers, OrchestratorMode.compare_active), F.data == "oc_cancel")
async def orchestrator_cancel(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Выйти из режима сравнения."""
    await state.set_state(ChatMode.active)
    from keyboards.menus import chat_menu
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    await callback.message.edit_text("❌ Режим сравнения отменён.")
    await callback.message.answer("Чем могу помочь?", reply_markup=chat_menu(user.language))
    await callback.answer()


@router.callback_query(StateFilter(OrchestratorMode.compare_active), F.data == "oc_exit")
async def orchestrator_exit(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Выйти из режима сравнения."""
    await state.set_state(ChatMode.active)
    from keyboards.menus import chat_menu
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    await callback.message.edit_text("❌ Режим сравнения выключен.")
    await callback.message.answer("Чем могу помочь?", reply_markup=chat_menu(user.language))
    await callback.answer()


@router.callback_query(StateFilter(OrchestratorMode.compare_active), F.data == "oc_abort")
async def orchestrator_abort(callback: CallbackQuery, state: FSMContext):
    """Прервать сравнение — отменить ожидание, показать готовые ответы."""
    await state.update_data(orchestrator_aborted=True)
    await callback.answer("⏹ Останавливаю...")


@router.message(StateFilter(OrchestratorMode.compare_active), F.text.in_({"❌ Выйти из сравнения", "❌ Exit comparison"}))
async def orchestrator_exit_text(message: Message, session: AsyncSession, state: FSMContext):
    """Выйти из режима сравнения по кнопке клавиатуры."""
    await state.set_state(ChatMode.active)
    from keyboards.menus import chat_menu
    from handlers.common import get_or_create_user
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    await message.answer("❌ Режим сравнения выключен.", reply_markup=chat_menu(user.language))


@router.message(StateFilter(OrchestratorMode.compare_active), F.text.in_({"Сменить провайдеров", "Switch providers"}))
async def orchestrator_change_providers(message: Message, session: AsyncSession, state: FSMContext):
    """Вернуться к выбору провайдеров."""
    from handlers.common import get_or_create_user
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    providers = await _get_compare_providers(session, user.id)
    if len(providers) < 2:
        await message.answer("⚠️ Нужно минимум 2 провайдера для сравнения.")
        return
    await state.set_state(OrchestratorMode.selecting_providers)
    await state.update_data(selected_providers=set())
    await message.answer(
        "Выбери 2+ провайдера для сравнения.",
        reply_markup=_provider_compare_keyboard(providers, set()),
    )


@router.message(StateFilter(OrchestratorMode.compare_active), F.text.in_({"Главная", "Home"}))
async def orchestrator_to_main(message: Message, session: AsyncSession, state: FSMContext):
    """Выйти из сравнения на главную."""
    await state.clear()
    from handlers.common import get_or_create_user
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    await message.answer("Главное меню", reply_markup=main_menu(user.language))


@router.message(StateFilter(OrchestratorMode.compare_active), F.text.in_({"Новый чат", "New chat"}))
async def orchestrator_new_chat(message: Message, session: AsyncSession, state: FSMContext):
    """Создать новый чат и выйти из сравнения."""
    from handlers.chat import get_active_provider
    from services.session_service import create_new_session
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)
    if provider:
        await create_new_session(session, user.id, provider.id)
    await state.set_state(ChatMode.active)
    await message.answer("<i>Новый чат</i> — чистая история.", parse_mode="HTML", reply_markup=chat_menu(user.language))


@router.message(StateFilter(OrchestratorMode.compare_active), F.text.in_({"Очистить историю", "Clear history"}))
async def orchestrator_clear_history(message: Message, session: AsyncSession, state: FSMContext):
    """Очистить историю чата и выйти из сравнения."""
    from handlers.chat import get_active_provider
    from sqlalchemy import delete as sql_delete
    from database.models import Message as DbMessage
    from services.session_service import get_or_create_active_session
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)
    if provider:
        chat_session = await get_or_create_active_session(session, user.id, provider.id)
        await session.execute(sql_delete(DbMessage).where(DbMessage.session_id == chat_session.id))
        await session.commit()
    await state.set_state(ChatMode.active)
    await message.answer("✅ История в этой сессии очищена.", reply_markup=chat_menu(user.language))


@router.message(StateFilter(OrchestratorMode.compare_active))
async def orchestrator_compare(message: Message, session: AsyncSession, state: FSMContext):
    """
    Отправить запрос всем выбранным провайдерам с индикацией прогресса,
    возможностью прервать и показать частичные результаты.
    """
    data = await state.get_data()
    providers: list = data.get("compare_providers", [])

    if not providers:
        await message.answer("⚠️ Нет выбранных провайдеров. Начни заново.")
        await state.clear()
        return

    text = message.text or message.caption or ""
    if not text.strip():
        await message.answer("Пожалуйста, отправь текстовое сообщение.")
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    # Сброс флага прерывания
    await state.update_data(orchestrator_aborted=False)

    # История первого провайдера (с учётом context_length и общего размера)
    from services.session_service import (
        get_or_create_active_session,
        get_session_messages,
    )
    active_session = await get_or_create_active_session(session, user.id, providers[0].id)
    history = await get_session_messages(session, active_session.id)
    # Обрезаем историю по минимальному context_length среди выбранных провайдеров
    max_history = min((p.active_model.context_length if p.active_model else 20) for p in providers)
    history = history[-max_history:] if len(history) > max_history else history
    # Дополнительно ограничиваем общий размер текста (чтобы избежать 413)
    MAX_HISTORY_CHARS = 12000
    while history and sum(len(m.content or "") for m in history) > MAX_HISTORY_CHARS:
        history.pop(0)  # удаляем самые старые сообщения
    history_dicts = [{"role": m.role, "content": m.content} for m in history]
    history_dicts.append({"role": "user", "content": text})

    # --- Стартовое сообщение с индикатором ---
    provider_icons: dict[int, str] = {}
    lines = [f"<b>Сравнение ответов</b>\n"]
    for p in providers:
        provider_icons[p.id] = "⏳"
        lines.append(f"⏳ {p.name}")

    status_msg = await message.answer(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🚫 Прервать", callback_data="oc_abort")]
        ]),
    )

    # --- Worker для одного провайдера ---
    async def _call_provider(provider: DbProvider):
        api_key = provider.get_api_key()
        if not api_key:
            return (provider.id, provider.name, "🔒 Нет API-ключа", "error")
        from services.ai_client import send_message
        try:
            response = await send_message(provider, history_dicts, text)
            result_text = response or "(пустой ответ)"
            return (provider.id, provider.name, result_text, "ok")
        except asyncio.CancelledError:
            return (provider.id, provider.name, "", "cancelled")
        except Exception as e:
            logger.exception("Ошибка при запросе к %s", provider.name)
            return (provider.id, provider.name, f"⚠️ {e}", "error")

    # --- Запускаем всех параллельно ---
    tasks: dict[int, asyncio.Task] = {
        p.id: asyncio.create_task(_call_provider(p)) for p in providers
    }
    completed_ids: set[int] = set()
    results: dict[int, tuple] = {}
    start_time = time.time()

    # --- Цикл ожидания с обновлением статуса ---
    while len(completed_ids) < len(providers):
        # Проверка флага прерывания
        sd = await state.get_data()
        aborted = sd.get("orchestrator_aborted", False)

        if aborted:
            # Отменяем ещё работающие задачи
            for pid, t in tasks.items():
                if pid not in completed_ids and not t.done():
                    t.cancel()
            # Даём отменённым задачам завершиться
            await asyncio.sleep(0.3)
            # Собираем результаты отменённых
            for pid, t in tasks.items():
                if pid not in completed_ids:
                    try:
                        t.result()  # CancelledError — ожидаемо
                    except asyncio.CancelledError:
                        pass
                    except Exception:
                        pass
                    completed_ids.add(pid)
                    name_cancelled = next(p.name for p in providers if p.id == pid)
                    results[pid] = (name_cancelled, "", "cancelled")
                    provider_icons[pid] = "⏹"
            break

        # Ждём завершения хотя бы одной задачи (таймаут — для обновления UI)
        done, _ = await asyncio.wait(
            tasks.values(), timeout=0.5, return_when=asyncio.FIRST_COMPLETED
        )

        for t in done:
            try:
                pid, name, resp_text, status = t.result()
            except asyncio.CancelledError:
                continue
            if pid not in completed_ids:
                completed_ids.add(pid)
                results[pid] = (name, resp_text, status)
                provider_icons[pid] = "✅" if status == "ok" else "❌"

        # --- Обновляем статус-сообщение ---
        sb_lines = [f"<b>Сравнение ответов</b> ({len(completed_ids)}/{len(providers)})\n"]
        for p in providers:
            icon = provider_icons.get(p.id, "⏳")
            sb_lines.append(f"{icon} {p.name}")

        elapsed = int(time.time() - start_time)
        sb_lines.append(f"\n⏱ {elapsed}с")

        try:
            await status_msg.edit_text(
                "\n".join(sb_lines),
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🚫 Прервать", callback_data="oc_abort")]
                ]),
            )
        except Exception:
            pass

    # ===== ВЫВОД РЕЗУЛЬТАТОВ =====
    sd = await state.get_data()
    was_aborted = sd.get("orchestrator_aborted", False)

    # Редактируем статус-сообщение в чистый заголовок
    fin_label = "✅ Сравнение готово" if not was_aborted else "⏹ Сравнение прервано"
    header_lines = [f"<b>{fin_label}</b>\n"]
    for p in providers:
        icon = provider_icons.get(p.id, "❌")
        header_lines.append(f"{icon} {p.name}")

    try:
        await status_msg.edit_text("\n".join(header_lines), parse_mode="HTML")
    except Exception:
        pass

    # Каждый успешный ответ — отдельным сообщением
    shown_any = False
    for p in providers:
        if p.id not in results:
            continue
        _, resp_text, status = results[p.id]
        if status == "ok" and resp_text:
            shown_any = True
            html_text = markdown_to_html(resp_text)
            # Бьём на чанки по 4000, если длинно
            chunks = [html_text[i:i+4000] for i in range(0, len(html_text), 4000)]
            for idx, chunk in enumerate(chunks):
                prefix = f"━━━━━━━━━━━━━━━━━━━━━━\n📌 <b>{p.name}</b>\n━━━━━━━━━━━━━━━━━━━━━━\n\n" if idx == 0 else ""
                await message.answer(f"{prefix}{chunk}", parse_mode="HTML")
        elif status == "error":
            shown_any = True
            await message.answer(f"❌ <b>{p.name}</b> — {resp_text}")

    if not shown_any:
        await message.answer("⚠️ Ни один провайдер не вернул ответа.")

    await state.set_state(OrchestratorMode.compare_active)
