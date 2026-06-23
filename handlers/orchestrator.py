"""
Хендлеры для orchestration режимов — сравнение ответов от нескольких провайдеров.
Выбор: провайдер → модель (мультивыбор) → провайдер → модель → Сравнить.
Кнопки отмены/старта — reply-меню, не инлайн.
"""
import asyncio
import logging
import time

from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton,
)
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from states.orchestrator import OrchestratorMode
from states.chat import ChatMode
from handlers.common import get_or_create_user, _get_user_lang
from handlers.chat import markdown_to_html
from keyboards.menus import compare_menu, chat_menu, main_menu
from database.models import User, Provider as DbProvider, Model
from services.translations import tr

logger = logging.getLogger(__name__)

router = Router(name="orchestrator")


# ──────────────────────────────────────────────
# Reply-клавиатуры для режимов выбора
# ──────────────────────────────────────────────

def _providers_menu(lang: str) -> ReplyKeyboardMarkup:
    """Reply-меню при выборе провайдеров."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "compare_go")),
                KeyboardButton(text=tr(lang, "cancel")),
            ],
        ],
        resize_keyboard=True,
        persistent=False,
    )


def _models_menu(lang: str) -> ReplyKeyboardMarkup:
    """Reply-меню при выборе моделей."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "compare_back_providers")),
                KeyboardButton(text=tr(lang, "cancel")),
            ],
        ],
        resize_keyboard=True,
        persistent=False,
    )


# ──────────────────────────────────────────────
# Вспомогательные функции
# ──────────────────────────────────────────────

async def _get_compare_providers(session: AsyncSession, user_id: int) -> list[DbProvider]:
    """Возвращает список провайдеров пользователя."""
    result = await session.execute(
        select(DbProvider).where(
            DbProvider.user_id == user_id,
        ).order_by(DbProvider.name)
    )
    return list(result.scalars().all())


def _build_provider_kb(
    providers: list[DbProvider],
    selected: dict[int, list[int]],  # provider_id → [model_id, ...]
    lang: str,
) -> InlineKeyboardMarkup:
    """Инлайн-клавиатура выбора провайдеров (без кнопок отмены/старта)."""
    kb = []
    for p in providers:
        mids = selected.get(p.id, [])
        if mids:
            label = tr(lang, "compare_provider_selected").format(name=p.name)
        else:
            label = tr(lang, "compare_provider_nomodel").format(name=p.name)
        kb.append([
            InlineKeyboardButton(text=label, callback_data=f"oc_provider:{p.id}")
        ])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def _build_model_kb(
    models: list[Model],
    provider_id: int,
    selected_ids: list[int],
    lang: str,
) -> InlineKeyboardMarkup:
    """Инлайн-клавиатура выбора моделей. Мультивыбор. Без reply-кнопок."""
    kb = []
    for m in models:
        mark = "• " if m.id in selected_ids else ""
        default_mark = " " if m.is_default else ""
        kb.append([
            InlineKeyboardButton(
                text=f"{mark}{m.model_name}{default_mark}",
                callback_data=f"oc_model:{provider_id}:{m.id}"
            )
        ])
    kb.append([
        InlineKeyboardButton(
            text=tr(lang, "compare_back_providers"),
            callback_data=f"oc_back_providers:{provider_id}"
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def _count_selected(selected: dict[int, list[int]]) -> int:
    """Сколько всего (провайдер, модель) пар выбрано."""
    return sum(len(v) for v in selected.values())


# ──────────────────────────────────────────────
# Вход в режим сравнения
# ──────────────────────────────────────────────

@router.message(F.text.in_({"Сравнить", "Compare"}))
async def orchestrator_start(message: Message, session: AsyncSession, state: FSMContext):
    """Вход в режим сравнения — выбор провайдеров."""
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)
    providers = await _get_compare_providers(session, user.id)

    if len(providers) < 2:
        await message.answer(tr(lang, "compare_min_providers"))
        return

    await state.set_state(OrchestratorMode.selecting_providers)
    await state.update_data(selected_models={})  # provider_id → [model_id, ...]

    await message.answer(
        tr(lang, "compare_choose_providers"),
        parse_mode="HTML",
        reply_markup=_build_provider_kb(providers, {}, lang),
    )
    await message.answer(
        tr(lang, "compare_select_provider"),
        reply_markup=_providers_menu(lang),
    )


# ──────────────────────────────────────────────
# Клик по провайдеру — показываем модели
# ──────────────────────────────────────────────

@router.callback_query(
    StateFilter(OrchestratorMode.selecting_providers),
    F.data.startswith("oc_provider:"),
)
async def orchestrator_show_models(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Нажали на провайдера — показываем его модели (мультивыбор)."""
    provider_id = int(callback.data.split(":")[1])
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = _get_user_lang(user)

    result = await session.execute(
        select(DbProvider).where(
            DbProvider.id == provider_id,
            (DbProvider.user_id == user.id) | (DbProvider.is_system == True),
        )
    )
    provider = result.scalar_one_or_none()
    if not provider:
        await callback.answer(tr(lang, "provider_not_found"), show_alert=True)
        return

    models_result = await session.execute(
        select(Model).where(
            Model.provider_id == provider_id,
            (Model.user_id == user.id) | (Model.is_system == True),
        ).order_by(Model.is_default.desc(), Model.id)
    )
    models = list(models_result.scalars().all())
    if not models:
        await callback.answer(tr(lang, "no_models_provider"), show_alert=True)
        return

    data = await state.get_data()
    selected_models: dict[int, list[int]] = data.get("selected_models", {})
    current_ids = selected_models.get(provider_id, [])

    await state.set_state(OrchestratorMode.selecting_model)
    await state.update_data(
        selecting_provider_id=provider_id,
        selecting_provider_name=provider.name,
        selected_models=selected_models,
    )

    await callback.message.edit_text(
        tr(lang, "compare_select_model").format(provider=provider.name),
        parse_mode="HTML",
        reply_markup=_build_model_kb(models, provider_id, current_ids, lang),
    )
    # Меняем reply-меню
    await callback.message.answer(
        tr(lang, "compare_select_model").format(provider=provider.name),
        reply_markup=_models_menu(lang),
    )
    await callback.answer()


# ──────────────────────────────────────────────
# Выбор модели (мультивыбор, не выкидывает)
# ──────────────────────────────────────────────

@router.callback_query(
    StateFilter(OrchestratorMode.selecting_model),
    F.data.startswith("oc_model:"),
)
async def orchestrator_pick_model(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Выбрали/отжали модель. Без выхода из списка моделей."""
    _, provider_id_str, model_id_str = callback.data.split(":")
    provider_id = int(provider_id_str)
    model_id = int(model_id_str)

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = _get_user_lang(user)

    data = await state.get_data()
    selected_models: dict[int, list[int]] = data.get("selected_models", {})

    # Toggle: если есть — убираем, если нет — добавляем
    current = selected_models.get(provider_id, [])
    if model_id in current:
        current.remove(model_id)
        if not current:
            del selected_models[provider_id]
        else:
            selected_models[provider_id] = current
    else:
        selected_models.setdefault(provider_id, []).append(model_id)

    await state.update_data(selected_models=selected_models)

    # Остаёмся в selecting_model, обновляем инлайн-клавиатуру
    models_result = await session.execute(
        select(Model).where(
            Model.provider_id == provider_id,
            (Model.user_id == user.id) | (Model.is_system == True),
        ).order_by(Model.is_default.desc(), Model.id)
    )
    models = list(models_result.scalars().all())
    current_ids = selected_models.get(provider_id, [])

    await callback.message.edit_text(
        tr(lang, "compare_select_model").format(
            provider=data.get("selecting_provider_name", "")
        ),
        parse_mode="HTML",
        reply_markup=_build_model_kb(models, provider_id, current_ids, lang),
    )
    await callback.answer()


# ──────────────────────────────────────────────
# Назад к провайдерам (из выбора модели)
# ──────────────────────────────────────────────

@router.callback_query(
    StateFilter(OrchestratorMode.selecting_model),
    F.data.startswith("oc_back_providers:"),
)
async def orchestrator_back_to_providers(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    """Назад из выбора модели в список провайдеров."""
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = _get_user_lang(user)

    data = await state.get_data()
    selected_models: dict[int, list[int]] = data.get("selected_models", {})

    providers = await _get_compare_providers(session, user.id)

    await state.set_state(OrchestratorMode.selecting_providers)
    await callback.message.edit_text(
        tr(lang, "compare_choose_providers"),
        parse_mode="HTML",
        reply_markup=_build_provider_kb(providers, selected_models, lang),
    )
    await callback.message.answer(
        tr(lang, "compare_select_provider"),
        reply_markup=_providers_menu(lang),
    )
    await callback.answer()


# ──────────────────────────────────────────────
# Кнопка «Сравнить» (текстовая / reply)
# ──────────────────────────────────────────────

@router.message(
    StateFilter(OrchestratorMode.selecting_providers),
    F.text.in_({"Сравнить!", "Compare!"}),
)
async def orchestrator_confirm_msg(message: Message, session: AsyncSession, state: FSMContext):
    """Нажали «Сравнить» на reply-клавиатуре."""
    await _start_comparison(message, session, state, is_callback=False)


async def _start_comparison(
    source: Message | CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
    is_callback: bool,
):
    """Запустить сравнение."""
    if is_callback:
        user = await get_or_create_user(session, source.from_user.id, source.from_user.username)
        lang = _get_user_lang(user)
    else:
        user = await get_or_create_user(session, source.from_user.id, source.from_user.username)
        lang = _get_user_lang(user)

    data = await state.get_data()
    selected_models: dict[int, list[int]] = data.get("selected_models", {})

    total_pairs = _count_selected(selected_models)
    if total_pairs < 2:
        if is_callback:
            await source.answer(tr(lang, "compare_go_disabled"), show_alert=True)
        else:
            await source.answer(tr(lang, "compare_go_disabled"))
        return

    # Загружаем провайдеров
    provider_ids = list(selected_models.keys())
    result = await session.execute(
        select(DbProvider).where(DbProvider.id.in_(provider_ids))
    )
    providers = {p.id: p for p in result.scalars().all()}

    # Загружаем модели
    all_model_ids = set()
    for mids in selected_models.values():
        all_model_ids.update(mids)
    models_result = await session.execute(
        select(Model).where(Model.id.in_(all_model_ids))
    )
    models = {m.id: m for m in models_result.scalars().all()}

    # Собираем все пары (provider, model)
    compare_pairs = []
    for pid, mids in selected_models.items():
        p = providers.get(pid)
        if not p:
            continue
        for mid in mids:
            m = models.get(mid)
            if m:
                compare_pairs.append({"provider": p, "model": m})

    if len(compare_pairs) < 2:
        if is_callback:
            await source.answer(tr(lang, "compare_no_selection"), show_alert=True)
        else:
            await source.answer(tr(lang, "compare_no_selection"))
        return

    await state.update_data(compare_pairs=compare_pairs)
    await state.set_state(OrchestratorMode.compare_active)

    names = [f"<code>{p['provider'].name}</code> ({p['model'].model_name})" for p in compare_pairs]
    text = tr(lang, "compare_active_title").format(names=", ".join(names))

    if is_callback:
        await source.message.edit_text(text, parse_mode="HTML")
        await source.message.answer(
            tr(lang, "compare_ready_prompt"),
            reply_markup=compare_menu(lang),
        )
        await source.answer()
    else:
        await source.answer(text, parse_mode="HTML")
        await source.answer(
            tr(lang, "compare_ready_prompt"),
            reply_markup=compare_menu(lang),
        )


# ──────────────────────────────────────────────
# Отмена (reply-кнопка)
# ──────────────────────────────────────────────

@router.message(
    StateFilter(OrchestratorMode.selecting_providers, OrchestratorMode.selecting_model),
    F.text.in_({"Отмена", "Cancel"}),
)
async def orchestrator_cancel_msg(message: Message, session: AsyncSession, state: FSMContext):
    """Отмена через reply-кнопку."""
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)

    await state.set_state(ChatMode.active)
    await message.answer(tr(lang, "compare_cancelled"), reply_markup=chat_menu(lang))


# ──────────────────────────────────────────────
# Выход / отмена (inline — legacy / callback)
# ──────────────────────────────────────────────

@router.callback_query(F.data == "oc_cancel")
async def orchestrator_cancel_cb(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = _get_user_lang(user)
    await state.set_state(ChatMode.active)
    await callback.message.edit_text(tr(lang, "compare_cancelled"))
    await callback.message.answer(tr(lang, "chat_how_can_i_help"), reply_markup=chat_menu(lang))
    await callback.answer()


@router.callback_query(F.data == "oc_exit")
async def orchestrator_exit_cb(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = _get_user_lang(user)
    await state.set_state(ChatMode.active)
    await callback.message.edit_text(tr(lang, "compare_exited"))
    await callback.message.answer(tr(lang, "chat_how_can_i_help"), reply_markup=chat_menu(lang))
    await callback.answer()


@router.callback_query(F.data == "oc_abort")
async def orchestrator_abort(callback: CallbackQuery, state: FSMContext):
    """Прервать сравнение."""
    await state.update_data(orchestrator_aborted=True)
    await callback.answer()


# ──────────────────────────────────────────────
# Текстовые команды во время сравнения
# ──────────────────────────────────────────────

@router.message(StateFilter(OrchestratorMode.compare_active), F.text.in_({" Выйти из сравнения", " Exit comparison"}))
async def orchestrator_exit_text(message: Message, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)
    await state.set_state(ChatMode.active)
    await message.answer(tr(lang, "compare_exited"), reply_markup=chat_menu(lang))


@router.message(StateFilter(OrchestratorMode.compare_active), F.text.in_({"Сменить провайдеров", "Switch providers"}))
async def orchestrator_change_providers(message: Message, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)

    providers = await _get_compare_providers(session, user.id)
    if len(providers) < 2:
        await message.answer(tr(lang, "compare_min_providers"))
        return

    data = await state.get_data()
    selected_models: dict[int, list[int]] = data.get("selected_models", {})

    await state.set_state(OrchestratorMode.selecting_providers)
    await message.answer(
        tr(lang, "compare_choose_providers"),
        parse_mode="HTML",
        reply_markup=_build_provider_kb(providers, selected_models, lang),
    )
    await message.answer(
        tr(lang, "compare_select_provider"),
        reply_markup=_providers_menu(lang),
    )


@router.message(StateFilter(OrchestratorMode.compare_active), F.text.in_({"Главная", "Home"}))
async def orchestrator_to_main(message: Message, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)
    await state.clear()
    await message.answer(tr(lang, "main_menu"), reply_markup=main_menu(lang))


@router.message(StateFilter(OrchestratorMode.compare_active), F.text.in_({"Новый чат", "New chat"}))
async def orchestrator_new_chat(message: Message, session: AsyncSession, state: FSMContext):
    from handlers.chat import get_active_provider
    from services.session_service import create_new_session
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)
    provider = await get_active_provider(session, user.id)
    if provider:
        await create_new_session(session, user.id, provider.id)
    await state.set_state(ChatMode.active)
    await message.answer(tr(lang, "new_chat_started"), parse_mode="HTML", reply_markup=chat_menu(lang))


@router.message(StateFilter(OrchestratorMode.compare_active), F.text.in_({"Очистить историю", "Clear history"}))
async def orchestrator_clear_history(message: Message, session: AsyncSession, state: FSMContext):
    from handlers.chat import get_active_provider
    from sqlalchemy import delete as sql_delete
    from database.models import Message as DbMessage
    from services.session_service import get_or_create_active_session
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)
    provider = await get_active_provider(session, user.id)
    if provider:
        chat_session = await get_or_create_active_session(session, user.id, provider.id)
        await session.execute(sql_delete(DbMessage).where(DbMessage.session_id == chat_session.id))
        await session.commit()
    await state.set_state(ChatMode.active)
    await message.answer(tr(lang, "history_cleared"), reply_markup=chat_menu(lang))


# ──────────────────────────────────────────────
# Назад к провайдерам (reply-кнопка из выбора модели)
# ──────────────────────────────────────────────

@router.message(
    StateFilter(OrchestratorMode.selecting_model),
    F.text.in_({"Назад к провайдерам", "Back to providers"}),
)
async def orchestrator_back_to_providers_msg(message: Message, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)

    data = await state.get_data()
    selected_models: dict[int, list[int]] = data.get("selected_models", {})

    providers = await _get_compare_providers(session, user.id)
    await state.set_state(OrchestratorMode.selecting_providers)
    await message.answer(
        tr(lang, "compare_choose_providers"),
        parse_mode="HTML",
        reply_markup=_build_provider_kb(providers, selected_models, lang),
    )
    await message.answer(
        tr(lang, "compare_select_provider"),
        reply_markup=_providers_menu(lang),
    )


# ──────────────────────────────────────────────
# Сравнить (reply-кнопка из выбора модели)
# Чтобы можно было жать Сравнить не возвращаясь к провайдерам
# ──────────────────────────────────────────────

@router.message(
    StateFilter(OrchestratorMode.selecting_model),
    F.text.in_({"Сравнить!", "Compare!"}),
)
async def orchestrator_confirm_from_models(message: Message, session: AsyncSession, state: FSMContext):
    """Запустить сравнение прямо из списка моделей."""
    await _start_comparison(message, session, state, is_callback=False)


# ──────────────────────────────────────────────
# Отправка запроса на сравнение
# ──────────────────────────────────────────────

@router.message(StateFilter(OrchestratorMode.compare_active))
async def orchestrator_compare(message: Message, session: AsyncSession, state: FSMContext):
    """Отправить запрос всем выбранным провайдерам с индикацией прогресса."""
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)

    data = await state.get_data()
    compare_pairs: list[dict] = data.get("compare_pairs", [])

    if not compare_pairs:
        await message.answer(tr(lang, "compare_no_selection"))
        await state.clear()
        return

    text = message.text or message.caption or ""
    if not text.strip():
        await message.answer(tr(lang, "compare_need_text"))
        return

    await state.update_data(orchestrator_aborted=False)

    from services.session_service import get_or_create_active_session, get_session_messages
    first_pair = compare_pairs[0]
    active_session = await get_or_create_active_session(session, user.id, first_pair["provider"].id)
    history = await get_session_messages(session, active_session.id)

    max_history = min(p["model"].context_length for p in compare_pairs)
    history = history[-max_history:] if len(history) > max_history else history
    MAX_HISTORY_CHARS = 12000
    while history and sum(len(m.content or "") for m in history) > MAX_HISTORY_CHARS:
        history.pop(0)
    history_dicts = [{"role": m.role, "content": m.content} for m in history]
    history_dicts.append({"role": "user", "content": text})

    provider_icons: dict[str, str] = {}
    lines = [tr(lang, "compare_results_title") + "\n"]
    for pair in compare_pairs:
        pid_key = f"{pair['provider'].id}:{pair['model'].id}"
        provider_icons[pid_key] = ""
        lines.append(f" {pair['provider'].name} ({pair['model'].model_name})")

    status_msg = await message.answer(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text=tr(lang, "compare_abort"),
                callback_data="oc_abort",
            )]
        ]),
    )

    async def _call_provider(pair: dict) -> tuple:
        provider = pair["provider"]
        model = pair["model"]
        api_key = provider.get_api_key()
        if not api_key:
            return (provider.id, provider.name, model.model_name, tr(lang, "orchestrator_no_api_key"), "error")
        from services.ai_client import send_message
        try:
            response = await send_message(provider, history_dicts, text, lang=lang)
            result_text = response or tr(lang, "orchestrator_empty_response")
            return (provider.id, provider.name, model.model_name, result_text, "ok")
        except asyncio.CancelledError:
            return (provider.id, provider.name, model.model_name, "", "cancelled")
        except Exception as e:
            logger.exception("Ошибка при запросе к %s (%s)", provider.name, model.model_name)
            return (provider.id, provider.name, model.model_name, f" {e}", "error")

    tasks: dict[str, asyncio.Task] = {}
    for pair in compare_pairs:
        pid_key = f"{pair['provider'].id}:{pair['model'].id}"
        tasks[pid_key] = asyncio.create_task(_call_provider(pair))

    completed_ids: set[str] = set()
    results: dict[str, tuple] = {}
    start_time = time.time()

    while len(completed_ids) < len(compare_pairs):
        sd = await state.get_data()
        aborted = sd.get("orchestrator_aborted", False)

        if aborted:
            for pid_key, t in tasks.items():
                if pid_key not in completed_ids and not t.done():
                    t.cancel()
            await asyncio.sleep(0.3)
            for pid_key, t in tasks.items():
                if pid_key not in completed_ids:
                    try:
                        t.result()
                    except asyncio.CancelledError:
                        pass
                    except Exception:
                        pass
                    completed_ids.add(pid_key)
                    pair = next(p for p in compare_pairs if f"{p['provider'].id}:{p['model'].id}" == pid_key)
                    results[pid_key] = (pair["provider"].id, pair["provider"].name, pair["model"].model_name, "", "cancelled")
                    provider_icons[pid_key] = ""
            break

        done, _ = await asyncio.wait(
            tasks.values(), timeout=0.5, return_when=asyncio.FIRST_COMPLETED
        )

        for t in done:
            try:
                pid, name, model_name, resp_text, status = t.result()
                pid_key = f"{pid}:{_find_model_id(compare_pairs, pid, model_name)}"
            except asyncio.CancelledError:
                continue
            if pid_key not in completed_ids:
                completed_ids.add(pid_key)
                for p in compare_pairs:
                    pk = f"{p['provider'].id}:{p['model'].id}"
                    if pk == pid_key:
                        results[pk] = (p["provider"].id, p["provider"].name, p["model"].model_name, resp_text, status)
                        provider_icons[pk] = "" if status == "ok" else ""
                        break

        sb_lines = [tr(lang, "compare_results_progress").format(done=len(completed_ids), total=len(compare_pairs)) + "\n"]
        for pair in compare_pairs:
            pid_key = f"{pair['provider'].id}:{pair['model'].id}"
            icon = provider_icons.get(pid_key, "")
            sb_lines.append(f"{icon} {pair['provider'].name} ({pair['model'].model_name})")

        elapsed = int(time.time() - start_time)
        sb_lines.append(f"\n {elapsed}с")
        try:
            await status_msg.edit_text("\n".join(sb_lines), parse_mode="HTML")
        except Exception:
            pass

    sd = await state.get_data()
    was_aborted = sd.get("orchestrator_aborted", False)
    fin_label = tr(lang, "compare_ready_label") if not was_aborted else tr(lang, "compare_aborted_label")
    header_lines = [f"<b>{fin_label}</b>\n"]
    for pair in compare_pairs:
        pid_key = f"{pair['provider'].id}:{pair['model'].id}"
        icon = provider_icons.get(pid_key, "")
        header_lines.append(f"{icon} {pair['provider'].name} ({pair['model'].model_name})")

    try:
        await status_msg.edit_text("\n".join(header_lines), parse_mode="HTML")
    except Exception:
        pass

    shown_any = False
    for pair in compare_pairs:
        pid_key = f"{pair['provider'].id}:{pair['model'].id}"
        if pid_key not in results:
            continue
        name, model_name, resp_text, status = \
            results[pid_key][2], results[pid_key][3], results[pid_key][4] if len(results[pid_key]) > 4 else "ok"
        # Fix: results store differently
        r = results[pid_key]
        status = r[4] if len(r) > 4 else "ok"
        if status == "ok" and len(r) > 3 and r[3]:
            shown_any = True
            html_text = markdown_to_html(r[3])
            chunks = [html_text[i:i+4000] for i in range(0, len(html_text), 4000)]
            for idx, chunk in enumerate(chunks):
                prefix = (
                    f"━━━━━━━━━━━━━━━━━━━━━━\n"
                    f" <b>{r[1]}</b> (<i>{r[2]}</i>)\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
                ) if idx == 0 else ""
                await message.answer(f"{prefix}{chunk}", parse_mode="HTML")
        elif status == "error" and len(r) > 3:
            shown_any = True
            await message.answer(f" <b>{r[1]}</b> (<i>{r[2]}</i>) — {r[3]}")

    if not shown_any:
        await message.answer(tr(lang, "compare_no_results"))

    await state.set_state(OrchestratorMode.compare_active)


def _find_model_id(compare_pairs: list[dict], provider_id: int, model_name: str) -> int:
    """Найти model_id по provider_id + model_name."""
    for p in compare_pairs:
        if p["provider"].id == provider_id and p["model"].model_name == model_name:
            return p["model"].id
    return 0
