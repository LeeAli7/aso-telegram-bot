"""
Настройки мультимодальности — специализированные провайдеры
для разных типов медиа (изображения, голос, TTS, документы).
"""
import logging
from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import User, Provider, ModalityProvider, Model
from services.translations import tr, get_lang
from keyboards.menus import (
    main_menu, settings_menu, multimodal_menu,
    multimodal_modality_inline,
)

router = Router()
logger = logging.getLogger(__name__)

# ──────────────────────────────────────
# FSM для ввода модели после выбора провайдера
# ──────────────────────────────────────


class MultimodalSetup(StatesGroup):
    waiting_model = State()


MODALITY_NAMES = {
    "vision": ("modality_vision", "multimodal_vision"),
    "stt": ("modality_stt", "multimodal_stt"),
    "tts": ("modality_tts", "multimodal_tts"),
    "documents": ("modality_documents", "multimodal_documents"),
}


# ──────────────────────────────────────
# Вход в меню мультимодальности
# ──────────────────────────────────────


# ──────────────────────────────────────
# Выбор модальности
# ──────────────────────────────────────


@router.message(StateFilter(None), F.text.in_({
    "📷 Изображения", "📷 Images",
    "🎤 Голос → текст", "🎤 Speech → text",
    "🔊 Текст → голос", "🔊 Text → speech",
    "📄 Документы", "📄 Documents",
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

    mp_result = await session.execute(
        select(ModalityProvider).where(
            ModalityProvider.user_id == user.id,
            ModalityProvider.modality == modality,
        )
    )
    mp = mp_result.scalar_one_or_none()

    providers_result = await session.execute(
        select(Provider).where(Provider.user_id == user.id)
    )
    providers = providers_result.scalars().all()

    modality_label = tr(lang, MODALITY_NAMES[modality][1])

    current_provider_id = mp.model.provider_id if mp and mp.model else None
    status_text = tr(lang, "multimodal_main_provider")
    if mp and mp.model:
        status_text = f"{tr(lang, 'multimodal_custom')}: <b>{mp.model.provider.name}</b> (<i>{mp.model.model_name}</i>)"

    await message.answer(
        f"<b>{modality_label}</b>\n\n"
        f"{status_text}",
        parse_mode="HTML",
        reply_markup=multimodal_modality_inline(providers, modality, current_provider_id, lang),
    )


def _detect_modality(text: str) -> str | None:
    if text in ("📷 Изображения", "📷 Images"):
        return "vision"
    if text in ("🎤 Голос → текст", "🎤 Speech → text"):
        return "stt"
    if text in ("🔊 Текст → голос", "🔊 Text → speech"):
        return "tts"
    if text in ("📄 Документы", "📄 Documents"):
        return "documents"
    return None


# ──────────────────────────────────────
# Обработка inline-выбора провайдера
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("mm_set:"))
async def mm_set_provider(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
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

    # Берём активную модель провайдера
    provider_result = await session.execute(
        select(Provider).where(Provider.id == provider_id)
    )
    provider = provider_result.scalar_one_or_none()
    if not provider or not provider.active_model:
        await callback.message.edit_text(
            tr(lang, "multimodal_no_model"),
            parse_mode="HTML",
        )
        return

    model_id = provider.active_model.id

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
           name=provider.name,
           model=provider.active_model.model_name),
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
# Назад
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
        reply_markup=multimodal_menu(lang),
    )
