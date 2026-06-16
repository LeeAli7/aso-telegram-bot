"""
Настройки мультимодальности — специализированные провайдеры и модели
для разных типов медиа (фото, видео, голос, TTS, поиск в интернете).
"""
import logging
from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import User, Provider, ModalityProvider, Model
from services.translations import tr, get_lang
from services.multimodal import MODALITY_MAP
from handlers.common import get_or_create_user
from handlers.models import AddModelFSM
from states.provider import AddProviderFSM
from keyboards.menus import (
    main_menu, settings_menu,
    multimodal_modality_inline, multimodal_models_inline,
    multimodal_choice_inline, multimodal_choice_menu,
    mm_provider_actions, mm_model_actions,
    back_menu, cancel_menu,
)

router = Router()
logger = logging.getLogger(__name__)

# ──────────────────────────────────────
# Маппинг модальностей в ключи переводов
# ──────────────────────────────────────

MODALITY_NAMES = {
    "photo": ("modality_vision", "multimodal_vision"),
    "video": ("modality_video", "multimodal_video"),
    "stt": ("modality_stt", "multimodal_stt"),
    "tts": ("modality_tts", "multimodal_tts"),
    "web_search": ("modality_web_search", "multimodal_web_search"),
}

# ──────────────────────────────────────
# Выбор модальности (из reply-меню)
# ──────────────────────────────────────


@router.message(StateFilter(None), F.text.in_({
    tr("ru", "multimodal_vision"), tr("en", "multimodal_vision"),
    tr("ru", "multimodal_video"), tr("en", "multimodal_video"),
    tr("ru", "multimodal_stt"), tr("en", "multimodal_stt"),
    tr("ru", "multimodal_tts"), tr("en", "multimodal_tts"),
    tr("ru", "multimodal_web_search"), tr("en", "multimodal_web_search"),
}))
async def cmd_multimodal_modality(message: Message, session: AsyncSession, state: FSMContext):
    result = await session.execute(
        select(User).where(User.telegram_id == message.from_user.id)
    )
    user = result.scalar_one_or_none()
    if not user:
        return
    lang = user.language or "ru"

    modality = _detect_modality(message.text)
    if not modality:
        return

    await _show_modality_settings(message, session, user.id, modality, lang, edit=False, state=state)


def _detect_modality(text: str) -> str | None:
    mapping = {
        tr("ru", "multimodal_vision"): "photo",
        tr("en", "multimodal_vision"): "photo",
        tr("ru", "multimodal_video"): "video",
        tr("en", "multimodal_video"): "video",
        tr("ru", "multimodal_stt"): "stt",
        tr("en", "multimodal_stt"): "stt",
        tr("ru", "multimodal_tts"): "tts",
        tr("en", "multimodal_tts"): "tts",
        tr("ru", "multimodal_web_search"): "web_search",
        tr("en", "multimodal_web_search"): "web_search",
    }
    return mapping.get(text)


# ──────────────────────────────────────
# Показать настройки модальности
# ──────────────────────────────────────


async def _show_modality_settings(
    msg_or_cb, session: AsyncSession, user_id: int,
    modality: str, lang: str, edit: bool = True,
    state: FSMContext | None = None,
):
    """Показывает список провайдеров для выбора под модальность."""
    mp_result = await session.execute(
        select(ModalityProvider).where(
            ModalityProvider.user_id == user_id,
            ModalityProvider.modality == modality,
        )
    )
    mp = mp_result.scalar_one_or_none()

    providers_result = await session.execute(
        select(Provider).where(Provider.user_id == user_id)
    )
    providers = providers_result.scalars().all()

    modality_label = tr(lang, MODALITY_NAMES[modality][1])

    current_provider_id = mp.model.provider_id if mp and mp.model else None
    current_model_name = mp.model.model_name if mp and mp.model else None

    status_text = tr(lang, "multimodal_main_provider")
    if mp and mp.model:
        status_text = (
            f"{tr(lang, 'multimodal_custom')}: "
            f"<b>{mp.model.provider.name}</b> (<i>{mp.model.model_name}</i>)"
        )

    text = (
        f"<b>{modality_label}</b>\n\n"
        f"{status_text}\n\n"
        f"{tr(lang, 'multimodal_choose_provider', modality=modality_label.lower())}"
    )

    inline_kb = multimodal_modality_inline(
        providers, modality, current_provider_id, current_model_name, lang
    )

    if state:
        await state.update_data(back_target="mm_providers", mm_modality=modality)

    if edit:
        await msg_or_cb.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=inline_kb,
        )
    else:
        await msg_or_cb.answer(
            text,
            parse_mode="HTML",
            reply_markup=inline_kb,
        )

    # Show reply actions keyboard (after initial message)
    reply_target = msg_or_cb.message if edit else msg_or_cb
    await reply_target.answer(
        tr(lang, "multimodal_choose_provider", modality=modality_label.lower()),
        reply_markup=mm_provider_actions(lang),
    )


# ──────────────────────────────────────
# Показать модели провайдера для выбора
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("mm_show_models:"))
async def mm_show_models(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await callback.answer()
    _, modality, provider_id = callback.data.split(":", 2)
    provider_id = int(provider_id)

    result = await session.execute(
        select(User).where(User.telegram_id == callback.from_user.id)
    )
    user = result.scalar_one_or_none()
    if not user:
        return
    lang = user.language or "ru"

    # Текущая настройка данной модальности
    mp_result = await session.execute(
        select(ModalityProvider).where(
            ModalityProvider.user_id == user.id,
            ModalityProvider.modality == modality,
        )
    )
    mp = mp_result.scalar_one_or_none()
    current_model_id = mp.model_id if mp else None

    # Модели провайдера
    models_result = await session.execute(
        select(Model).where(
            Model.provider_id == provider_id,
            Model.user_id == user.id,
        )
    )
    models = models_result.scalars().all()

    provider_result = await session.execute(
        select(Provider).where(Provider.id == provider_id)
    )
    provider = provider_result.scalar_one_or_none()
    provider_name = provider.name if provider else "?"

    await callback.message.edit_text(
        f"<b>{provider_name}</b> — {tr(lang, MODALITY_NAMES[modality][1])}\n\n"
        f"{tr(lang, 'compare_select_model', provider=provider_name)}",
        parse_mode="HTML",
        reply_markup=multimodal_models_inline(
            models, modality, provider_id, current_model_id, lang
        ),
    )

    await state.update_data(
        back_target="mm_models",
        mm_modality=modality,
        mm_provider_id=provider_id,
    )
    await callback.message.answer(
        tr(lang, "compare_select_model", provider=provider_name),
        reply_markup=mm_model_actions(lang),
    )


# ──────────────────────────────────────
# Установить модель для модальности
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("mm_set_model:"))
async def mm_set_model(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    _, modality, model_id = callback.data.split(":", 2)
    model_id = int(model_id)

    result = await session.execute(
        select(User).where(User.telegram_id == callback.from_user.id)
    )
    user = result.scalar_one_or_none()
    if not user:
        return
    lang = user.language or "ru"

    model_result = await session.execute(
        select(Model).where(Model.id == model_id)
    )
    model = model_result.scalar_one_or_none()
    if not model:
        await callback.message.edit_text(tr(lang, "model_not_found"))
        return

    # Upsert: удаляем старую запись, создаём новую
    await session.execute(
        ModalityProvider.__table__.delete().where(
            ModalityProvider.user_id == user.id,
            ModalityProvider.modality == modality,
        )
    )
    mp = ModalityProvider(
        user_id=user.id,
        modality=modality,
        model_id=model_id,
        model_name=None,
    )
    session.add(mp)
    await session.commit()

    await callback.message.edit_text(
        tr(lang, "multimodal_set_done",
           modality=tr(lang, MODALITY_NAMES[modality][0]),
           name=model.provider.name,
           model=model.model_name),
        parse_mode="HTML",
    )


# ──────────────────────────────────────
# Сброс на основного провайдера
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("mm_reset:"))
async def mm_reset(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    modality = callback.data.split(":", 1)[1]

    result = await session.execute(
        select(User).where(User.telegram_id == callback.from_user.id)
    )
    user = result.scalar_one_or_none()
    if not user:
        return
    lang = user.language or "ru"

    await session.execute(
        ModalityProvider.__table__.delete().where(
            ModalityProvider.user_id == user.id,
            ModalityProvider.modality == modality,
        )
    )
    await session.commit()

    await callback.message.edit_text(
        tr(lang, "multimodal_reset_done"),
        parse_mode="HTML",
    )


# ──────────────────────────────────────
# Выбор модальности через inline
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("mm_choice:"))
async def mm_choice(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await callback.answer()
    modality = callback.data.split(":", 1)[1]

    result = await session.execute(
        select(User).where(User.telegram_id == callback.from_user.id)
    )
    user = result.scalar_one_or_none()
    if not user:
        return
    lang = user.language or "ru"

    await _show_modality_settings(callback, session, user.id, modality, lang, edit=True, state=state)


@router.callback_query(F.data == "mm_choice_back")
async def mm_choice_back(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()

    result = await session.execute(
        select(User).where(User.telegram_id == callback.from_user.id)
    )
    user = result.scalar_one_or_none()
    if not user:
        return

    await callback.message.delete()


# ──────────────────────────────────────
# Добавить провайдера (FSM в контексте мультимодальности)
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("mm_add_provider:"))
async def mm_add_provider(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await callback.answer()

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = user.language or "ru"

    await state.set_state(AddProviderFSM.name)
    await state.update_data(lang=lang)

    await callback.message.edit_text(
        tr(lang, "providers_step1_short"),
        parse_mode="HTML",
        reply_markup=None,
    )
    await callback.message.answer(
        tr(lang, "providers_step1"),
        reply_markup=back_menu(lang),
    )


# ──────────────────────────────────────
# Добавить модель (FSM в контексте мультимодальности)
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("mm_add_model:"))
async def mm_add_model(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await callback.answer()
    _, modality, provider_id = callback.data.split(":", 2)
    provider_id = int(provider_id)

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = user.language or "ru"

    provider_result = await session.execute(
        select(Provider).where(Provider.id == provider_id)
    )
    provider = provider_result.scalar_one_or_none()

    await state.set_state(AddModelFSM.model_name)
    await state.update_data(provider_id=provider_id, lang=lang)

    await callback.message.edit_text(
        f"<b>{provider.name if provider else '?'}</b> — {tr(lang, 'models_add_name')}",
        parse_mode="HTML",
        reply_markup=None,
    )
    await callback.message.answer(
        tr(lang, "models_add_name"),
        reply_markup=cancel_menu(lang),
    )


# ──────────────────────────────────────
# Назад к провайдерам (из списка моделей)
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("mm_back_to_providers:"))
async def mm_back_to_providers(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await callback.answer()
    modality = callback.data.split(":", 1)[1]

    result = await session.execute(
        select(User).where(User.telegram_id == callback.from_user.id)
    )
    user = result.scalar_one_or_none()
    if not user:
        return
    lang = user.language or "ru"

    await _show_modality_settings(callback, session, user.id, modality, lang, edit=True, state=state)


# ──────────────────────────────────────
# Текстовые хендлеры для ReplyKeyboard (Add/Back)
# ──────────────────────────────────────


@router.message(StateFilter(None), F.text == tr("ru", "providers_add"))
@router.message(StateFilter(None), F.text == tr("en", "providers_add"))
async def mm_text_add_provider(message: Message, session: AsyncSession, state: FSMContext):
    """Start AddProvider FSM from multimodal ReplyKeyboard."""
    data = await state.get_data()
    modality = data.get("mm_modality")
    if not modality:
        return  # not in multimodal context

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = user.language or "ru"

    await state.set_state(AddProviderFSM.name)
    await state.update_data(lang=lang, mm_modality=modality, back_target="mm_providers")

    await message.answer(
        tr(lang, "providers_step1"),
        reply_markup=back_menu(lang),
    )


@router.message(StateFilter(None), F.text == tr("ru", "models_add"))
@router.message(StateFilter(None), F.text == tr("en", "models_add"))
async def mm_text_add_model(message: Message, session: AsyncSession, state: FSMContext):
    """Start AddModel FSM from multimodal ReplyKeyboard."""
    data = await state.get_data()
    modality = data.get("mm_modality")
    provider_id = data.get("mm_provider_id")
    if not modality or not provider_id:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = user.language or "ru"

    await state.set_state(AddModelFSM.model_name)
    await state.update_data(provider_id=provider_id, lang=lang, mm_modality=modality, back_target="mm_models")

    await message.answer(
        tr(lang, "models_add_name"),
        reply_markup=cancel_menu(lang),
    )


@router.message(StateFilter(None), F.text == tr("ru", "mm_back_to_modalities"))
@router.message(StateFilter(None), F.text == tr("en", "mm_back_to_modalities"))
async def mm_text_back_to_modalities(message: Message, session: AsyncSession, state: FSMContext):
    """Back from provider list to modality chooser."""
    await state.update_data(back_target="multimodal_choice")

    result = await session.execute(
        select(User).where(User.telegram_id == message.from_user.id)
    )
    user = result.scalar_one_or_none()
    if not user:
        return
    lang = user.language or "ru"

    await message.answer(
        tr(lang, "multimodal_title"),
        parse_mode="HTML",
        reply_markup=multimodal_choice_menu(lang),
    )


@router.message(StateFilter(None), F.text == tr("ru", "mm_back_to_providers"))
@router.message(StateFilter(None), F.text == tr("en", "mm_back_to_providers"))
async def mm_text_back_to_providers(message: Message, session: AsyncSession, state: FSMContext):
    """Back from model list to provider selection."""
    data = await state.get_data()
    modality = data.get("mm_modality")
    if not modality:
        return

    result = await session.execute(
        select(User).where(User.telegram_id == message.from_user.id)
    )
    user = result.scalar_one_or_none()
    if not user:
        return
    lang = user.language or "ru"

    await _show_modality_settings(message, session, user.id, modality, lang, edit=False, state=state)


# ──────────────────────────────────────
# Назад в меню мультимодальности
# ──────────────────────────────────────


@router.callback_query(F.data == "mm_back")
async def mm_back(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    result = await session.execute(
        select(User).where(User.telegram_id == callback.from_user.id)
    )
    user = result.scalar_one_or_none()
    if not user:
        return
    lang = user.language or "ru"

    await callback.message.delete()
    await callback.message.answer(
        tr(lang, "multimodal_title"),
        parse_mode="HTML",
        reply_markup=multimodal_choice_menu(lang),
    )
