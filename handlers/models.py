"""
Управление моделями: добавление, редактирование, выбор активной модели.
Модель — это настроенный экземпляр ИИ-модели на провайдере.
"""
import logging
from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete as sql_delete

from database.models import User, Provider, Model, ModalityEndpoint
from keyboards.menus import (
    main_menu, models_list_inline, model_actions_inline,
    model_edit_inline, model_capabilities_inline, cancel_menu, back_menu,
)
from handlers.common import get_or_create_user, _get_user_lang
from services.translations import tr

router = Router()
logger = logging.getLogger(__name__)


class AddModelFSM(StatesGroup):
    model_name = State()
    temperature = State()
    context_length = State()


class EditModelFSM(StatesGroup):
    waiting_field = State()  # какое поле редактируем


# ──────────────────────────────────────
# Вход в список моделей провайдера
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("models_list:"))
async def models_list(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    provider_id = int(callback.data.split(":", 1)[1])

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = user.language or "ru"

    provider_result = await session.execute(
        select(Provider).where(
            Provider.id == provider_id,
            (Provider.user_id == user.id) | (Provider.is_system == True),
        )
    )
    provider = provider_result.scalar_one_or_none()
    if not provider:
        await callback.message.edit_text(tr(lang, "models_no_provider"))
        return

    models_result = await session.execute(
        select(Model).where(
            Model.provider_id == provider_id,
            (Model.user_id == user.id) | (Model.is_system == True),
        ).order_by(Model.is_default.desc(), Model.id)
    )
    models = models_result.scalars().all()

    # Filter out models used only as multimodal endpoints
    me_result = await session.execute(
        select(ModalityEndpoint.model_id).where(
            ModalityEndpoint.user_id == user.id,
        )
    )
    modality_model_ids = {row[0] for row in me_result.fetchall()}
    models = [m for m in models if m.id not in modality_model_ids or m.is_default]

    await callback.message.edit_text(
        tr(lang, "models_title").format(name=provider.name),
        parse_mode="HTML",
        reply_markup=models_list_inline(models, provider_id, lang, is_system=provider.is_system, active_model_id=provider.active_model_id),
    )


# ──────────────────────────────────────
# Создание новой модели (FSM)
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("model_add:"))
async def model_add_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    await callback.answer()
    provider_id = int(callback.data.split(":", 1)[1])

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = user.language or "ru"

    # Блокируем добавление моделей к системному провайдеру
    provider_result = await session.execute(
        select(Provider).where(Provider.id == provider_id)
    )
    provider = provider_result.scalar_one_or_none()
    if provider and provider.is_system:
        await callback.message.edit_text(tr(lang, "models_no_add_system"))
        return

    await state.set_state(AddModelFSM.model_name)
    await state.update_data(provider_id=provider_id, lang=lang)

    await callback.message.edit_text(
        tr(lang, "models_add_name"),
        parse_mode="HTML",
        reply_markup=None,
    )
    await callback.message.answer(
        tr(lang, "models_add_name"),
        reply_markup=cancel_menu(lang),
    )


@router.message(AddModelFSM.model_name)
async def model_add_name(message: Message, state: FSMContext):
    data = await state.get_data()
    lang = data.get("lang", "ru")
    name = message.text.strip()
    if not name:
        await message.answer(tr(lang, "models_err_name"))
        return

    await state.update_data(model_name=name)
    await state.set_state(AddModelFSM.temperature)

    await message.answer(
        tr(lang, "models_add_temperature"),
        parse_mode="HTML",
        reply_markup=cancel_menu(lang),
    )


@router.message(AddModelFSM.temperature)
async def model_add_temperature(message: Message, state: FSMContext):
    data = await state.get_data()
    lang = data.get("lang", "ru")
    try:
        temp = float(message.text.strip().replace(",", "."))
        if temp < 0 or temp > 2:
            raise ValueError
    except ValueError:
        await message.answer(tr(lang, "models_err_temperature"))
        return

    await state.update_data(temperature=temp)
    await state.set_state(AddModelFSM.context_length)

    await message.answer(
        tr(lang, "models_add_context"),
        parse_mode="HTML",
        reply_markup=cancel_menu(lang),
    )


@router.message(AddModelFSM.context_length)
async def model_add_context_length(message: Message, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    lang = data.get("lang", "ru")
    try:
        ctx = int(message.text.strip())
        if ctx < 1 or ctx > 200:
            raise ValueError
    except ValueError:
        await message.answer(tr(lang, "models_err_context"))
        return

    provider_id = data["provider_id"]
    model_name = data["model_name"]
    temperature = data.get("temperature", 0.7)

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    if not user:
        return

    # Создаём модель
    new_model = Model(
        user_id=user.id,
        provider_id=provider_id,
        model_name=model_name,
        temperature=temperature,
        context_length=ctx,
        is_default=False,
    )
    session.add(new_model)
    await session.commit()

    await state.clear()

    # Return to model list after creation
    provider_result = await session.execute(
        select(Provider).where(
            Provider.id == provider_id,
            (Provider.user_id == user.id) | (Provider.is_system == True),
        )
    )
    provider = provider_result.scalar_one_or_none()

    await message.answer(
        tr(lang, "models_added").format(name=model_name, provider=provider.name if provider else "?"),
        parse_mode="HTML",
        reply_markup=ReplyKeyboardRemove(),
    )

    # Показываем список моделей
    models_result = await session.execute(
        select(Model).where(
            Model.provider_id == provider_id,
            (Model.user_id == user.id) | (Model.is_system == True),
        ).order_by(Model.is_default.desc(), Model.id)
    )
    models = models_result.scalars().all()
    # Filter out multimodal-only models
    me_result = await session.execute(
        select(ModalityEndpoint.model_id).where(
            ModalityEndpoint.user_id == user.id,
        )
    )
    modality_ids = {row[0] for row in me_result.fetchall()}
    models = [m for m in models if m.id not in modality_ids or m.is_default]
    await message.answer(
        tr(lang, "models_title").format(name=provider.name if provider else "?"),
        parse_mode="HTML",
        reply_markup=models_list_inline(models, provider_id, lang, is_system=provider.is_system if provider else False, active_model_id=provider.active_model_id if provider else None),
    )


# ──────────────────────────────────────
# Действия над моделью (inline)
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("model_action:"))
async def model_action(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await callback.answer()
    _, model_id, action = callback.data.split(":", 2)
    model_id = int(model_id)

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = user.language or "ru"

    model_result = await session.execute(
        select(Model).where(
            Model.id == model_id,
            (Model.user_id == user.id) | (Model.is_system == True),
        )
    )
    model = model_result.scalar_one_or_none()
    if not model:
        await callback.message.edit_text(tr(lang, "models_not_found"))
        return

    if action == "set_default":
        # Убираем default со всех моделей этого провайдера
        await session.execute(
            Model.__table__.update().where(
                Model.provider_id == model.provider_id,
                (Model.user_id == user.id) | (Model.is_system == True),
            ).values(is_default=False)
        )
        model.is_default = True

        # Обновляем active_model_id у провайдера
        provider_result = await session.execute(
            select(Provider).where(Provider.id == model.provider_id)
        )
        provider = provider_result.scalar_one_or_none()
        if provider:
            provider.active_model = model
        await session.commit()

        await callback.message.edit_text(
            tr(lang, "models_default_set").format(name=model.display_name),
            parse_mode="HTML",
        )
        await callback.message.answer(
            tr(lang, "main_menu"),
            reply_markup=main_menu(lang),
        )
    elif action == "delete":
        if model.is_system:
            await callback.answer(tr(lang, "models_no_delete_system"), show_alert=True)
            return
        pid = model.provider_id
        await session.execute(
            sql_delete(Model).where(Model.id == model_id)
        )
        await session.commit()

        await callback.message.edit_text(
            tr(lang, "models_deleted").format(name=model.display_name),
            parse_mode="HTML",
        )
        await callback.message.answer(
            tr(lang, "main_menu"),
            reply_markup=main_menu(lang),
        )
    elif action == "caps":
        await callback.message.edit_text(
            tr(lang, "models_caps_title").format(name=model.display_name),
            parse_mode="HTML",
            reply_markup=model_capabilities_inline(model, lang),
        )
    elif action == "edit":
        await callback.message.edit_text(
            f"<b>{model.display_name}</b>\n\n"
            f"{tr(lang, 'models_edit')}:",
            parse_mode="HTML",
            reply_markup=model_edit_inline(model, lang),
        )
    elif action == "info":
        await callback.message.edit_text(
            f"<b>{model.display_name}</b>\n"
            f"{tr(lang, 'models_field_temperature')}: {model.temperature}\n"
            f"{tr(lang, 'models_field_context')}: {model.context_length}\n"
            f"{tr(lang, 'models_field_prompt')}: {model.system_prompt or '—'}\n"
            f"{tr(lang, 'models_field_default')}: {'да' if model.is_default else '—'}\n"
            f"V: {model.supports_vision} | "
            f"STT: {model.supports_stt} | "
            f"TTS: {model.supports_tts} | "
            f"D: {model.supports_documents}",
            parse_mode="HTML",
            reply_markup=model_actions_inline(model, lang),
        )
    elif action in ("edit_temp", "edit_ctx", "edit_prompt"):
        _field_map = {
            "edit_temp": ("temperature", tr(lang, "models_edit_temp_title")),
            "edit_ctx": ("context_length", tr(lang, "models_edit_ctx_title")),
            "edit_prompt": ("system_prompt", tr(lang, "models_edit_prompt_title")),
        }
        field, title = _field_map[action]
        await state.update_data(
            edit_model_id=model.id,
            edit_field=field,
            edit_model_name=model.display_name,
        )
        await state.set_state(EditModelFSM.waiting_field)
        await callback.message.edit_text(
            title,
            parse_mode="HTML",
        )
        await callback.message.answer(
            tr(lang, "cancel"),
            reply_markup=back_menu(lang),
        )


# ──────────────────────────────────────
# Редактирование полей модели
# ──────────────────────────────────────


@router.message(EditModelFSM.waiting_field)
async def model_edit_field(message: Message, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    field = data.get("edit_field")
    model_id = data.get("edit_model_id")
    model_name = data.get("edit_model_name", "?")

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    if not user:
        await state.clear()
        return
    lang = user.language or "ru"

    if field in ("temperature",):
        try:
            val = float(message.text.strip().replace(",", "."))
            if val < 0 or val > 2:
                raise ValueError
        except ValueError:
            await message.answer(tr(lang, "models_err_temperature"))
            return
    elif field in ("context_length",):
        try:
            val = int(message.text.strip())
            if val < 1 or val > 200:
                raise ValueError
        except ValueError:
            await message.answer(tr(lang, "models_err_context"))
            return
    elif field == "system_prompt":
        text = message.text.strip()
        val = None if text == "-" else text

    result = await session.execute(
        select(Model).where(Model.id == model_id)
    )
    model = result.scalar_one_or_none()
    if not model:
        await message.answer(tr(lang, "models_not_found"))
        await state.clear()
        return

    setattr(model, field, val)
    await session.commit()

    await state.clear()

    await message.answer(
        f" <b>{model_name}</b>: "
        f"{tr(lang, f'models_field_{field}')} = <code>{val}</code>",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardRemove(),
    )
    await message.answer(
        f"<b>{model.display_name}</b>\n"
        f"{tr(lang, 'models_field_temperature')}: {model.temperature}\n"
        f"{tr(lang, 'models_field_context')}: {model.context_length}\n"
        f"{tr(lang, 'models_field_prompt')}: {model.system_prompt or '—'}\n"
        f"{tr(lang, 'models_field_default')}: {'да' if model.is_default else '—'}\n"
        f"V: {model.supports_vision} | "
        f"STT: {model.supports_stt} | "
        f"TTS: {model.supports_tts} | "
        f"D: {model.supports_documents}",
        parse_mode="HTML",
        reply_markup=model_actions_inline(model, lang),
    )


# ──────────────────────────────────────
# Переключение возможностей модели
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("model_cap:"))
async def model_toggle_cap(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    _, model_id, cap = callback.data.split(":", 2)

    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = user.language or "ru"

    model_result = await session.execute(
        select(Model).where(
            Model.id == int(model_id),
            (Model.user_id == user.id) | (Model.is_system == True),
        )
    )
    model = model_result.scalar_one_or_none()
    if not model:
        await callback.message.edit_text(tr(lang, "models_not_found"))
        return

    toggle_map = {
        "vision": "supports_vision",
        "stt": "supports_stt",
        "tts": "supports_tts",
        "documents": "supports_documents",
    }

    field = toggle_map.get(cap)
    if field:
        current = getattr(model, field)
        setattr(model, field, not current)
        await session.commit()

    await callback.message.edit_text(
        tr(lang, "models_caps_title").format(name=model.display_name),
        parse_mode="HTML",
        reply_markup=model_capabilities_inline(model, lang),
    )


# ──────────────────────────────────────
# Назад к списку провайдеров
# ──────────────────────────────────────


@router.callback_query(F.data.startswith("models_back_providers:"))
async def models_back_to_providers(callback: CallbackQuery, session: AsyncSession):
    await callback.answer()
    await callback.message.delete()
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    if not user:
        return
    lang = user.language or "ru"
    await callback.message.answer(
        tr(lang, "providers_menu_title"),
        reply_markup=main_menu(lang),
    )
