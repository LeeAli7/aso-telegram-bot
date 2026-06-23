"""
Настройки мультимодальности — выбор провайдера, потом модели.
"""
import logging
from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from database.models import User, Model, Provider, ModalityEndpoint
from services.translations import tr, get_lang
from handlers.common import get_or_create_user
from keyboards.menus import (
    multimodal_modality_inline, multimodal_models_inline,
    mm_provider_actions, mm_model_actions,
    back_menu,
)

router = Router()
logger = logging.getLogger(__name__)

MODALITY_NAMES = {
    "photo": ("modality_vision", "multimodal_vision"),
    "video": ("modality_video", "multimodal_video"),
    "stt": ("modality_stt", "multimodal_stt"),
    "tts": ("modality_tts", "multimodal_tts"),
    "web_search": ("modality_web_search", "multimodal_web_search"),
}


@router.message(F.text.in_({
    tr("ru", "multimodal_vision"), tr("en", "multimodal_vision"),
    tr("ru", "multimodal_video"), tr("en", "multimodal_video"),
    tr("ru", "multimodal_stt"), tr("en", "multimodal_stt"),
    tr("ru", "multimodal_tts"), tr("en", "multimodal_tts"),
    tr("ru", "multimodal_web_search"), tr("en", "multimodal_web_search"),
}))
async def cmd_multimodal_modality(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    if not user:
        return
    lang = user.language or "ru"

    modality = _detect_modality(message.text)
    if not modality:
        return

    await _show_providers(message, session, user.id, modality, lang, edit=False, state=state)


def _detect_modality(text: str) -> str | None:
    mapping = {}
    for lang_code in ("ru", "en"):
        for mod in ("photo", "video", "stt", "tts", "web_search"):
            mapping[tr(lang_code, MODALITY_NAMES[mod][1])] = mod
    return mapping.get(text)


# ─── Шаг 1: показать провайдеров ────────────────────────


async def _show_providers(
    msg_or_cb, session: AsyncSession, user_id: int,
    modality: str, lang: str, edit: bool = True,
    state: FSMContext | None = None,
):
    """Показывает провайдеров. Внутри каждого — его модели."""
    me_result = await session.execute(
        select(ModalityEndpoint).where(
            ModalityEndpoint.user_id == user_id,
            ModalityEndpoint.modality == modality,
        )
    )
    me = me_result.scalar_one_or_none()
    current_model_id = me.model_id if me else None

    providers_result = await session.execute(
        select(Provider)
        .options(selectinload(Provider.models))
        .where(Provider.user_id == user_id)
    )
    providers = providers_result.scalars().all()

    # Filter: only providers that have at least one model with this capability
    capability_map = {
        'vision': 'supports_vision',
        'stt': 'supports_stt',
        'tts': 'supports_tts',
        'photo': 'supports_vision',
        'video': 'supports_vision',
        'documents': 'supports_documents',
        'web_search': 'supports_web_search',
    }
    cap_attr = capability_map.get(modality)
    if cap_attr:
        providers = [p for p in providers if any(
            getattr(m, cap_attr, False) for m in (p.models or [])
        )]

    # Always include the provider with the currently selected model, if any
    if me and me.model and me.model.provider not in providers:
        providers = list(providers)
        providers.insert(0, me.model.provider)

    modality_label = tr(lang, MODALITY_NAMES[modality][1])

    if me and me.model:
        status_text = (
            f"{tr(lang, 'multimodal_custom')}: "
            f"<b>{me.model.provider.name}</b> (<i>{me.model.model_name}</i>)"
        )
    else:
        status_text = tr(lang, "multimodal_main_provider")

    text = (
        f"<b>{modality_label}</b>\n\n"
        f"{status_text}\n\n"
        f"{tr(lang, 'multimodal_choose_provider', modality=modality_label.lower())}"
    )

    inline_kb = multimodal_modality_inline(providers, modality, current_model_id, lang)

    if state:
        await state.update_data(back_target="mm_providers", mm_modality=modality)

    if edit:
        await msg_or_cb.message.edit_text(text, parse_mode="HTML", reply_markup=inline_kb)
    else:
        await msg_or_cb.answer(text, parse_mode="HTML", reply_markup=inline_kb)

    reply_target = msg_or_cb.message if edit else msg_or_cb
    await reply_target.answer(
        tr(lang, "multimodal_choose_provider", modality=modality_label.lower()),
        reply_markup=mm_provider_actions(lang),
    )


# ─── Шаг 2: показать модели выбранного провайдера ────────


@router.callback_query(F.data.startswith("mm_show_models:"))
async def mm_show_models(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await callback.answer()
    _, modality, provider_id = callback.data.split(":", 2)
    provider_id = int(provider_id)

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    if not user:
        return
    lang = user.language or "ru"

    provider_result = await session.execute(select(Provider).where(Provider.id == provider_id))
    provider = provider_result.scalar_one_or_none()
    if not provider:
        await callback.message.edit_text(tr(lang, "provider_not_found"))
        return

    # Текущая настройка
    me_result = await session.execute(
        select(ModalityEndpoint).where(
            ModalityEndpoint.user_id == user.id,
            ModalityEndpoint.modality == modality,
        )
    )
    me = me_result.scalar_one_or_none()
    current_model_id = me.model_id if me else None

    # Модели этого провайдера
    models_result = await session.execute(
        select(Model).where(
            Model.provider_id == provider_id,
            (Model.user_id == user.id) | (Model.is_system == True),
        )
    )
    models = models_result.scalars().all()

    if not models:
        await callback.message.edit_text(
            tr(lang, "multimodal_no_models_for_provider", name=provider.name),
            parse_mode="HTML",
        )
        return

    from keyboards.menus import multimodal_models_inline
    await callback.message.edit_text(
        f"<b>{provider.name}</b> — {tr(lang, MODALITY_NAMES[modality][1])}\n\n"
        f"{tr(lang, 'compare_select_model', provider=provider.name)}",
        parse_mode="HTML",
        reply_markup=multimodal_models_inline(models, modality, provider_id, current_model_id, lang),
    )

    await callback.message.answer(
        tr(lang, "models_actions_hint", provider=provider.name),
        reply_markup=mm_model_actions(lang),
    )

    await state.update_data(
        back_target="mm_models",
        mm_modality=modality,
        mm_provider_id=provider_id,
    )


# ─── Установить модель для модальности ─────────────────


@router.callback_query(F.data.startswith("mm_set_model:"))
async def mm_set_model(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    _, modality, model_id = callback.data.split(":", 2)
    model_id = int(model_id)

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    if not user:
        return
    lang = user.language or "ru"

    model_result = await session.execute(select(Model).where(Model.id == model_id))
    model = model_result.scalar_one_or_none()
    if not model:
        await callback.message.edit_text(tr(lang, "model_not_found"))
        return

    # Validate that model supports this modality
    _cap_for_modality = {
        'vision': 'supports_vision',
        'photo': 'supports_vision',
        'video': 'supports_vision',
        'stt': 'supports_stt',
        'tts': 'supports_tts',
        'documents': 'supports_documents',
        'web_search': 'supports_web_search',
    }
    required_cap = _cap_for_modality.get(modality)
    if required_cap and not getattr(model, required_cap, False):
        await callback.message.edit_text(
            tr(lang, "multimodal_not_supported",
               modality=tr(lang, MODALITY_NAMES.get(modality, (modality, modality))[0]))
        )
        return

    await session.execute(
        ModalityEndpoint.__table__.delete().where(
            ModalityEndpoint.user_id == user.id,
            ModalityEndpoint.modality == modality,
        )
    )
    me = ModalityEndpoint(user_id=user.id, modality=modality, model_id=model_id)
    session.add(me)
    await session.commit()

    await callback.message.edit_text(
        tr(lang, "multimodal_set_done",
           modality=tr(lang, MODALITY_NAMES[modality][0]),
           name=model.provider.name,
           model=model.model_name),
        parse_mode="HTML",
    )


# ─── Сброс ──────────────────────────────────────────────


@router.callback_query(F.data.startswith("mm_reset:"))
async def mm_reset(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    modality = callback.data.split(":", 1)[1]

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    if not user:
        return
    lang = user.language or "ru"

    await session.execute(
        ModalityEndpoint.__table__.delete().where(
            ModalityEndpoint.user_id == user.id,
            ModalityEndpoint.modality == modality,
        )
    )
    await session.commit()

    await callback.message.edit_text(tr(lang, "multimodal_reset_done"), parse_mode="HTML")


# ─── Inline выбор модальности ──────────────────────────


@router.callback_query(F.data.startswith("mm_choice:"))
async def mm_choice(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await callback.answer()
    modality = callback.data.split(":", 1)[1]
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    if not user:
        return
    lang = user.language or "ru"
    await _show_providers(callback, session, user.id, modality, lang, edit=True, state=state)


@router.callback_query(F.data == "mm_choice_back")
async def mm_choice_back(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    if not user:
        return
    await callback.message.delete()


# ─── Назад к провайдерам ───────────────────────────────


@router.callback_query(F.data.startswith("mm_back_to_providers:"))
async def mm_back_to_providers(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await callback.answer()
    modality = callback.data.split(":", 1)[1]
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    if not user:
        return
    lang = user.language or "ru"
    await _show_providers(callback, session, user.id, modality, lang, edit=True, state=state)


# ─── Добавить провайдера ──────────────────────────────


@router.callback_query(F.data.startswith("mm_add_provider:"))
async def mm_add_provider(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await callback.answer()
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = user.language or "ru"

    from states.provider import AddProviderFSM
    await state.set_state(AddProviderFSM.name)
    await state.update_data(lang=lang)

    await callback.message.edit_text(tr(lang, "providers_step1_short"), parse_mode="HTML", reply_markup=None)
    await callback.message.answer(tr(lang, "providers_step1"), reply_markup=back_menu(lang))


# ─── Добавить модель (из контекста мультимодальности) ──


@router.message(StateFilter(None), F.text == tr("ru", "models_add"))
@router.message(StateFilter(None), F.text == tr("en", "models_add"))
async def mm_text_add_model(message: Message, session: AsyncSession, state: FSMContext):
    """Add model from multimodal — no temp/context, just name + defaults."""
    data = await state.get_data()
    modality = data.get("mm_modality")
    if not modality:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = user.language or "ru"
    provider_id = data.get("mm_provider_id")

    if not provider_id:
        providers_result = await session.execute(
            select(Provider).where(
                (Provider.user_id == user.id) | (Provider.is_system == True)
            )
        )
        providers = providers_result.scalars().all()
        if not providers:
            await message.answer(tr(lang, "no_providers_yet"))
            return
        from keyboards.menus import providers_list_inline
        await message.answer(
            tr(lang, "choose_provider_first"),
            reply_markup=providers_list_inline(providers, f"mm_pick_provider:{modality}", lang),
        )
        return

    # Skip full FSM — just ask for name, create with defaults
    await state.set_state("MMAddModel")
    await state.update_data(provider_id=provider_id, lang=lang, mm_modality=modality, back_target="mm_models")
    await message.answer(
        tr(lang, "mm_model_add_name_only"),
        reply_markup=back_menu(lang),
    )


@router.message(StateFilter("MMAddModel"), F.text)
async def mm_add_model_name(message: Message, session: AsyncSession, state: FSMContext):
    """Creates a modal model with defaults — no temp/ctx."""
    data = await state.get_data()
    provider_id = data.get("provider_id")
    lang = data.get("lang", "ru")
    model_name = message.text.strip()
    if not model_name:
        await message.answer(tr(lang, "models_err_name"))
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    if not user:
        await state.clear()
        return

    modality = data.get("mm_modality")

    # Set the capability flag based on modality
    _cap_for_modality = {
        'vision': 'supports_vision',
        'photo': 'supports_vision',
        'video': 'supports_vision',
        'stt': 'supports_stt',
        'tts': 'supports_tts',
        'documents': 'supports_documents',
        'web_search': 'supports_web_search',
    }
    cap_field = _cap_for_modality.get(modality)
    cap_kwargs = {cap_field: True} if cap_field else {}

    new_model = Model(
        user_id=user.id,
        provider_id=provider_id,
        model_name=model_name,
        temperature=0.7,
        context_length=0,
        is_default=False,
        **cap_kwargs,
    )
    session.add(new_model)
    await session.commit()

    prov_result = await session.execute(select(Provider).where(Provider.id == provider_id))
    provider = prov_result.scalar_one_or_none()
    await state.clear()

    await message.answer(
        tr(lang, "models_added", name=model_name, provider=provider.name if provider else "?"),
        parse_mode="HTML",
    )

    # Re-show provider's model list
    if modality:
        await _show_providers(message, session, user.id, modality, lang, edit=False)


@router.callback_query(F.data.startswith("mm_pick_provider:"))
async def mm_pick_provider_for_model(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await callback.answer()
    _, modality, provider_id = callback.data.split(":", 2)
    provider_id = int(provider_id)
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = user.language or "ru"

    await state.set_state("MMAddModel")
    await state.update_data(provider_id=provider_id, lang=lang, mm_modality=modality, back_target="mm_models")
    await callback.message.edit_text(tr(lang, "mm_model_add_name_only"))
    await callback.message.answer(tr(lang, "mm_model_add_name_only"), reply_markup=back_menu(lang))


# ─── ReplyKeyboard хендлеры ──────────────────────────


@router.message(StateFilter(None), F.text == tr("ru", "providers_add"))
@router.message(StateFilter(None), F.text == tr("en", "providers_add"))
async def mm_text_add_provider(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    modality = data.get("mm_modality")
    if not modality:
        return
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = user.language or "ru"

    from states.provider import AddProviderFSM
    await state.set_state(AddProviderFSM.name)
    await state.update_data(lang=lang, mm_modality=modality, back_target="mm_providers")
    await message.answer(tr(lang, "providers_step1"), reply_markup=back_menu(lang))


@router.message(StateFilter(None), F.text == tr("ru", "mm_back_to_modalities"))
@router.message(StateFilter(None), F.text == tr("en", "mm_back_to_modalities"))
async def mm_text_back_to_modalities(message: Message, session: AsyncSession, state: FSMContext):
    await state.update_data(back_target="multimodal_choice")
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    if not user:
        return
    lang = user.language or "ru"
    from keyboards.menus import multimodal_choice_menu
    await message.answer(
        tr(lang, "multimodal_title"),
        parse_mode="HTML",
        reply_markup=multimodal_choice_menu(lang),
    )


@router.message(StateFilter(None), F.text == tr("ru", "mm_back_to_providers"))
@router.message(StateFilter(None), F.text == tr("en", "mm_back_to_providers"))
async def mm_text_back_to_providers(message: Message, session: AsyncSession, state: FSMContext):
    """Возвращает из списка моделей к списку провайдеров."""
    data = await state.get_data()
    modality = data.get("mm_modality")
    if not modality:
        return
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    if not user:
        return
    lang = user.language or "ru"
    await _show_providers(message, session, user.id, modality, lang, edit=False, state=state)


@router.callback_query(F.data == "mm_back")
async def mm_back(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    if not user:
        return
    lang = user.language or "ru"
    from keyboards.menus import multimodal_choice_menu
    await callback.message.delete()
    await callback.message.answer(
        tr(lang, "multimodal_title"),
        parse_mode="HTML",
        reply_markup=multimodal_choice_menu(lang),
    )
