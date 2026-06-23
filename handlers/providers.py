from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete as sql_delete
from sqlalchemy.orm import selectinload

from database.models import User, Provider, Model, ModalityEndpoint, Message as DbMessage
from keyboards.menus import (
    main_menu, providers_menu, back_menu,
    providers_list_inline, provider_actions_inline,
    confirm_delete_inline, edit_provider_menu, edit_back_menu,
)
from states.provider import AddProviderFSM, EditProviderFSM
from handlers.common import get_or_create_user, _get_user_lang
from services.translations import tr
from urllib.parse import urlparse

router = Router()


# ──────────────────────────────────────────────
# Кнопка «Назад» в inline-списках
# ──────────────────────────────────────────────

@router.callback_query(F.data == "providers_back")
async def providers_back_cb(callback: CallbackQuery, session: AsyncSession):
    user_result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = user_result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await callback.message.delete()
    await callback.message.answer(tr(lang, "providers_title"), reply_markup=providers_menu(lang))
    await callback.answer()


# ──────────────────────────────────────────────
# Меню провайдеров
# ──────────────────────────────────────────────

@router.message(F.text.in_({"Провайдеры", "Providers"}))
async def providers_main(message: Message, state: FSMContext, session: AsyncSession):
    await state.clear()
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await state.update_data(lang=lang)
    await message.answer(tr(lang, "providers_title"), reply_markup=providers_menu(lang))


# ──────────────────────────────────────────────
# Добавление провайдера (FSM)
# ──────────────────────────────────────────────

@router.message(F.text.in_({"Добавить провайдера", "Add provider"}))
async def add_provider_start(message: Message, state: FSMContext, session: AsyncSession):
    await state.set_state(AddProviderFSM.name)
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await state.update_data(lang=lang)
    await message.answer(tr(lang, "providers_step1"), reply_markup=back_menu(lang))


@router.message(AddProviderFSM.name)
async def add_provider_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(AddProviderFSM.base_url)
    data = await state.get_data()
    lang = data.get("lang", "ru")
    await message.answer(tr(lang, "providers_step2"), reply_markup=back_menu(lang))


@router.message(AddProviderFSM.base_url)
async def add_provider_url(message: Message, state: FSMContext):
    data = await state.get_data()
    lang = data.get("lang", "ru")
    url = message.text.strip().rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        await message.answer(tr(lang, "providers_err_url_format"))
        return
    await state.update_data(base_url=url)
    await state.set_state(AddProviderFSM.api_key)
    await message.answer(tr(lang, "providers_step3"), reply_markup=back_menu(lang))


@router.message(AddProviderFSM.api_key)
async def add_provider_key(message: Message, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    lang = data.get("lang", "ru")
    key = message.text.strip()
    if len(key) < 6:
        await message.answer(tr(lang, "providers_err_key_short"))
        return
    # Сохраняем API-ключ в FSM
    await state.update_data(api_key=key)
    data = await state.get_data()
    await state.clear()

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    result = await session.execute(
        select(Provider).where(Provider.user_id == user.id)
    )
    existing = result.scalars().all()
    is_active = len(existing) == 0

    provider = Provider(
        user_id=user.id,
        name=data["name"],
        base_url=data["base_url"],
        is_active=is_active,
    )
    provider.set_api_key(data["api_key"])
    session.add(provider)
    await session.commit()

    # Редирект на управление провайдером
    lang = _get_user_lang(user)
    text = (
        f"<b>{provider.name}</b>\n"
        + tr(lang, "providers_detail").format(
            status=tr(lang, "providers_status_active") if is_active else tr(lang, "providers_status_inactive")
        )
    )
    text += f"\nURL: <code>{provider.base_url}</code>"
    await message.answer(
        text,
        reply_markup=provider_actions_inline(provider.id, lang=lang),
        parse_mode="HTML",
    )




# ──────────────────────────────────────────────
# Список провайдеров
# ──────────────────────────────────────────────

@router.message(F.text.in_({"Мои провайдеры", "My providers"}))
async def list_providers(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)

    result = await session.execute(
        select(Provider)
        .options(selectinload(Provider.models))
        .where(
            (Provider.user_id == user.id) | (Provider.is_system == True)
        )
    )
    providers = result.scalars().all()
    # Sort: user providers first, then system
    providers.sort(key=lambda p: (0 if not p.is_system else 1))

    # Filter: exclude providers whose ALL models are multimodal-only
    me_result = await session.execute(
        select(ModalityEndpoint.model_id).where(
            ModalityEndpoint.user_id == user.id
        )
    )
    modality_model_ids = {row[0] for row in me_result.fetchall()}
    providers = [p for p in providers if any(
        m.id not in modality_model_ids for m in (p.models or [])
    )]

    if not providers:
        await message.answer(
            tr(lang, "providers_empty"),
            reply_markup=providers_menu(lang)
        )
        return

    await message.answer(
        tr(lang, "providers_list_title"),
        reply_markup=providers_list_inline(providers, action="manage", lang=lang)
    )


@router.callback_query(F.data.startswith("manage:"))
async def manage_provider(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])

    result = await session.execute(select(Provider).where(Provider.id == provider_id))
    provider = result.scalar_one_or_none()

    if not provider:
        await callback.answer(tr("ru", "providers_not_found"), show_alert=True)
        return

    lang = _get_user_lang(None)
    if provider.user_id:
        user_result = await session.execute(select(User).where(User.id == provider.user_id))
        provider_user = user_result.scalar_one_or_none()
        lang = _get_user_lang(provider_user)

    status = tr(lang, "providers_status_active") if provider.is_active else tr(lang, "providers_status_inactive")
    text = (
        f"<b>{provider.name}</b>\n"
        + tr(lang, "providers_detail").format(status=status)
    )
    if not provider.is_system:
        text += f"\nURL: <code>{provider.base_url}</code>"

    if provider.is_system:
        text += f"\n\n<i>{tr(lang, 'system_restricted')}</i>"

    await callback.message.edit_text(
        text,
        reply_markup=provider_actions_inline(provider_id, lang=lang, is_system=provider.is_system),
        parse_mode="HTML"
    )
    await callback.answer()


# ──────────────────────────────────────────────
# Переключение активного провайдера
# ──────────────────────────────────────────────

@router.message(F.text.in_({"Переключить провайдера", "Switch provider"}))
async def switch_provider_menu(message: Message, session: AsyncSession):
    await _show_switch_providers(message, session)


@router.message(F.text.in_({"Сменить провайдера", "Switch provider"}))
async def switch_provider_from_chat(message: Message, session: AsyncSession):
    await _show_switch_providers(message, session)


async def _show_switch_providers(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)

    result = await session.execute(
        select(Provider)
        .options(selectinload(Provider.models))
        .where(
            (Provider.user_id == user.id) | (Provider.is_system == True)
        )
    )
    providers = result.scalars().all()
    providers.sort(key=lambda p: (0 if not p.is_system else 1))

    # Filter: exclude providers whose ALL models are multimodal-only
    me_result = await session.execute(
        select(ModalityEndpoint.model_id).where(
            ModalityEndpoint.user_id == user.id
        )
    )
    modality_model_ids = {row[0] for row in me_result.fetchall()}
    providers = [p for p in providers if any(
        m.id not in modality_model_ids for m in (p.models or [])
    )]

    if not providers:
        await message.answer(tr(lang, "providers_empty_short"))
        return

    await message.answer(
        tr(lang, "providers_switch_title"),
        reply_markup=providers_list_inline(providers, action="switch", lang=lang)
    )


@router.callback_query(F.data.startswith("switch:"))
async def switch_provider(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])

    # Берём юзера из колбэка, а не из provider.user_id
    user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
    lang = _get_user_lang(user)

    provider = await session.get(Provider, provider_id)
    if not provider:
        await callback.answer(tr(lang, "providers_not_found"), show_alert=True)
        return

    # Деактивируем ВСЕ провайдеры пользователя (не трогаем системный)
    user_providers = await session.execute(
        select(Provider).where(Provider.user_id == user.id)
    )
    for p in user_providers.scalars().all():
        p.is_active = False

    # Активируем выбранный
    provider.is_active = True
    await session.commit()

    await callback.message.edit_text(
        tr(lang, "providers_switched").format(name=provider.name),
        parse_mode="HTML"
    )
    await callback.answer(tr(lang, "providers_switched_toast").format(name=provider.name))


# ──────────────────────────────────────────────
# Удаление провайдера (с подтверждением)
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("delete:"))
async def delete_provider_confirm(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
    
    result = await session.execute(select(Provider).where(Provider.id == provider_id))
    prov = result.scalar_one_or_none()
    
    if prov and prov.is_system:
        # Определяем язык из того, кто вызвал колбэк
        cb_user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
        await callback.answer(tr(cb_user, "system_cannot_delete"), show_alert=True)
        return

    if prov:
        user_result = await session.execute(select(User).where(User.id == prov.user_id))
        prov_user = user_result.scalar_one_or_none()
        lang = _get_user_lang(prov_user)
    else:
        lang = "ru"

    await callback.message.edit_text(
        tr(lang, "providers_delete_confirm"),
        reply_markup=confirm_delete_inline(provider_id, lang=lang)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_delete:"))
async def delete_provider_execute(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])

    result = await session.execute(select(Provider).where(Provider.id == provider_id))
    provider = result.scalar_one_or_none()

    if not provider:
        await callback.answer(tr("ru", "providers_deleted_already"), show_alert=True)
        return

    # Get lang
    user_result = await session.execute(select(User).where(User.id == provider.user_id))
    provider_user = user_result.scalar_one_or_none()
    lang = _get_user_lang(provider_user)

    # Сохраняем нужные поля ДО удаления объекта из сессии
    name = provider.name
    was_active = provider.is_active
    user_id = provider.user_id  # сохраняем как int — после commit объект detached

    # Каскадное удаление сообщений, потом провайдера
    await session.execute(
        sql_delete(DbMessage).where(DbMessage.provider_id == provider_id)
    )
    await session.delete(provider)
    await session.commit()
    # После этой строки обращаться к provider нельзя — объект detached

    # Если удалённый был активным — автоматически активируем первый оставшийся
    if was_active:
        remaining = await session.execute(
            select(Provider).where(Provider.user_id == user_id).order_by(Provider.id.asc()).limit(1)
        )
        next_provider = remaining.scalar_one_or_none()
        if next_provider:
            next_provider.is_active = True
            await session.commit()
            await callback.message.edit_text(
                tr(lang, "providers_deleted").format(name=name, next=next_provider.name)
            )
            await callback.answer()
            return

    await callback.message.edit_text(tr(lang, "providers_deleted_solo").format(name=name))
    await callback.answer()


# ──────────────────────────────────────────────
# Конец хендлеров провайдеров
# ──────────────────────────────────────────────


# ──────────────────────────────────────────────
# Редактирование провайдера
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("edit:"))
async def edit_provider_start(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
    
    # Проверяем, не системный ли
    prov_result = await session.execute(select(Provider).where(Provider.id == provider_id))
    prov = prov_result.scalar_one_or_none()
    if prov and prov.is_system:
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
        await callback.answer(tr(user, "system_cannot_edit"), show_alert=True)
        return
    
    result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await callback.message.edit_text(
        tr(lang, "providers_edit_title"),
        reply_markup=edit_provider_menu(provider_id, lang=lang)
    )
    await callback.answer()



@router.callback_query(F.data.startswith("edit_name:"))
async def edit_name_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
    result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await state.update_data(lang=lang)
    await state.set_state(EditProviderFSM.edit_name)
    await state.update_data(provider_id=provider_id, field="name")
    await callback.message.edit_text(tr(lang, "providers_edit_name"), reply_markup=edit_back_menu(provider_id, lang=lang))
    await callback.answer()


@router.callback_query(F.data.startswith("edit_url:"))
async def edit_url_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
    result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await state.update_data(lang=lang)
    await state.set_state(EditProviderFSM.edit_url)
    await state.update_data(provider_id=provider_id, field="base_url")
    await callback.message.edit_text(tr(lang, "providers_edit_base_url"), reply_markup=edit_back_menu(provider_id, lang=lang))
    await callback.answer()


@router.callback_query(F.data.startswith("edit_key:"))
async def edit_key_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
    result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await state.update_data(lang=lang)
    await state.set_state(EditProviderFSM.edit_key)
    await state.update_data(provider_id=provider_id, field="api_key")
    await callback.message.edit_text(tr(lang, "providers_edit_api_key"), reply_markup=edit_back_menu(provider_id, lang=lang))
    await callback.answer()





async def save_edit_field(message: Message, state: FSMContext, session: AsyncSession, field: str):
    """Сохранение отредактированного поля."""
    data = await state.get_data()
    provider_id = data["provider_id"]
    lang = data.get("lang", "ru")
    new_value = message.text.strip()

    result = await session.execute(select(Provider).where(Provider.id == provider_id))
    provider = result.scalar_one_or_none()

    if not provider:
        await message.answer(tr("ru", "providers_not_found"), reply_markup=main_menu("ru"))
        await state.clear()
        return

    # Валидация и сохранение
    if field == "base_url":
        parsed = urlparse(new_value.rstrip("/"))
        if parsed.scheme not in ("http", "https"):
            await message.answer(tr(lang, "providers_err_url_format"))
            return
        provider.base_url = new_value.rstrip("/")
    elif field == "api_key":
        if len(new_value) < 6:
            await message.answer(tr(lang, "providers_err_key_short"))
            return
        provider.set_api_key(new_value)
    elif field == "name":
        provider.name = new_value

    await session.commit()
    await state.clear()

    # Get user language
    user_result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    edit_user = user_result.scalar_one_or_none()
    edit_lang = edit_user.language if edit_user else "ru"

    field_keys = {
        "name": "providers_field_name",
        "base_url": "providers_field_base_url",
        "api_key": "providers_field_api_key",
    }

    await message.answer(
        tr(edit_lang, "providers_updated").format(field=tr(edit_lang, field_keys.get(field, field))),
        reply_markup=main_menu(edit_lang)
    )


@router.message(EditProviderFSM.edit_name)
async def edit_name_save(message: Message, state: FSMContext, session: AsyncSession):
    await save_edit_field(message, state, session, "name")


@router.message(EditProviderFSM.edit_url)
async def edit_url_save(message: Message, state: FSMContext, session: AsyncSession):
    await save_edit_field(message, state, session, "base_url")


@router.message(EditProviderFSM.edit_key)
async def edit_key_save(message: Message, state: FSMContext, session: AsyncSession):
    await save_edit_field(message, state, session, "api_key")



