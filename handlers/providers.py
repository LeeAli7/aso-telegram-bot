from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete as sql_delete

from database.models import User, Provider, Message as DbMessage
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
async def providers_back_cb(callback: CallbackQuery):
    await callback.message.delete()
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

@router.message(F.text.in_({"➕ Добавить провайдера", "➕ Add provider"}))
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
async def add_provider_key(message: Message, state: FSMContext):
    data = await state.get_data()
    lang = data.get("lang", "ru")
    key = message.text.strip()
    if len(key) < 6:
        await message.answer(tr(lang, "providers_err_key_short"))
        return
    await state.update_data(api_key=key)
    await state.set_state(AddProviderFSM.model)
    await message.answer(tr(lang, "providers_step4"), reply_markup=back_menu(lang))


@router.message(AddProviderFSM.model)
async def add_provider_model(message: Message, state: FSMContext):
    await state.update_data(model=message.text.strip())
    await state.set_state(AddProviderFSM.system_prompt)
    data = await state.get_data()
    lang = data.get("lang", "ru")
    await message.answer(tr(lang, "providers_step5"), reply_markup=back_menu(lang))


@router.message(AddProviderFSM.system_prompt)
async def add_provider_system_prompt(message: Message, state: FSMContext):
    text = message.text.strip()
    prompt = None if text == "-" else text
    await state.update_data(system_prompt=prompt)
    await state.set_state(AddProviderFSM.temperature)
    data = await state.get_data()
    lang = data.get("lang", "ru")
    await message.answer(tr(lang, "providers_step6"), reply_markup=back_menu(lang))


@router.message(AddProviderFSM.temperature)
async def add_provider_temperature(message: Message, state: FSMContext):
    data = await state.get_data()
    lang = data.get("lang", "ru")
    try:
        temp = float(message.text.strip().replace(",", "."))
        if not 0.0 <= temp <= 2.0:
            raise ValueError
    except ValueError:
        await message.answer(tr(lang, "providers_err_temp_range"))
        return

    await state.update_data(temperature=temp)
    await state.set_state(AddProviderFSM.context_length)
    await message.answer(tr(lang, "providers_step7"), reply_markup=back_menu(lang))


@router.message(AddProviderFSM.context_length)
async def add_provider_context_length(message: Message, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    lang = data.get("lang", "ru")
    try:
        ctx = int(message.text.strip())
        if ctx < 1 or ctx > 200:
            raise ValueError
    except ValueError:
        await message.answer(tr(lang, "providers_err_context_range"))
        return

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
        model=data["model"],
        system_prompt=data.get("system_prompt"),
        temperature=data["temperature"],
        context_length=ctx,
        is_active=is_active,
    )
    provider.set_api_key(data["api_key"])
    session.add(provider)
    await session.commit()

    await message.answer(
        tr(lang, "providers_added").format(
            name=data["name"],
            model=data["model"],
            active_hint=tr(lang, "providers_first_active") if is_active else ""
        ),
        reply_markup=main_menu(_get_user_lang(user))
    )


# ──────────────────────────────────────────────
# Список провайдеров
# ──────────────────────────────────────────────

@router.message(F.text.in_({"Мои провайдеры", "My providers"}))
async def list_providers(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)

    result = await session.execute(
        select(Provider).where(Provider.user_id == user.id)
    )
    providers = result.scalars().all()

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

    # Get user language
    user_result = await session.execute(select(User).where(User.id == provider.user_id))
    provider_user = user_result.scalar_one_or_none()
    lang = _get_user_lang(provider_user)

    status = tr(lang, "providers_status_active") if provider.is_active else tr(lang, "providers_status_inactive")
    prompt_text = tr(lang, "providers_prompt_yes") if provider.system_prompt else tr(lang, "providers_prompt_no")
    text = (
        f"<b>{provider.name}</b>\n"
        + tr(lang, "providers_detail").format(
            status=status,
            model=provider.model,
            temperature=provider.temperature,
            context=provider.context_length,
            prompt=prompt_text
        )
    )
    text += f"\nURL: <code>{provider.base_url}</code>"

    await callback.message.edit_text(
        text,
        reply_markup=provider_actions_inline(provider_id, lang=lang),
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
        select(Provider).where(Provider.user_id == user.id)
    )
    providers = result.scalars().all()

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

    result = await session.execute(select(Provider).where(Provider.id == provider_id))
    provider = result.scalar_one_or_none()

    if not provider:
        await callback.answer(tr("ru", "providers_not_found"), show_alert=True)
        return

    # Get user language
    user_result = await session.execute(select(User).where(User.id == provider.user_id))
    provider_user = user_result.scalar_one_or_none()
    lang = _get_user_lang(provider_user)

    # Снимаем флаг у всех провайдеров пользователя
    all_result = await session.execute(
        select(Provider).where(Provider.user_id == provider.user_id)
    )
    for p in all_result.scalars().all():
        p.is_active = (p.id == provider_id)

    await session.commit()

    await callback.message.edit_text(
        tr(lang, "providers_switched").format(name=provider.name, model=provider.model),
        parse_mode="HTML"
    )
    await callback.answer(tr(lang, "providers_switched_toast").format(name=provider.name))


# ──────────────────────────────────────────────
# Удаление провайдера (с подтверждением)
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("delete:"))
async def delete_provider_confirm(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
    
    # Get lang from provider's user
    result = await session.execute(select(Provider).where(Provider.id == provider_id))
    prov = result.scalar_one_or_none()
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
# Очистка истории провайдера
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("clear_history:"))
async def clear_provider_history(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
    
    # Get lang from provider's user
    result = await session.execute(select(Provider).where(Provider.id == provider_id))
    prov = result.scalar_one_or_none()
    if prov:
        user_result = await session.execute(select(User).where(User.id == prov.user_id))
        prov_user = user_result.scalar_one_or_none()
        lang = _get_user_lang(prov_user)
    else:
        lang = "ru"

    await session.execute(
        sql_delete(DbMessage).where(DbMessage.provider_id == provider_id)
    )
    await session.commit()

    await callback.answer(tr(lang, "providers_history_cleared"), show_alert=True)


# ──────────────────────────────────────────────
# Конец хендлеров провайдеров
# ──────────────────────────────────────────────


# ──────────────────────────────────────────────
# Редактирование провайдера
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("edit:"))
async def edit_provider_start(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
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


@router.callback_query(F.data.startswith("edit_model:"))
async def edit_model_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
    result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await state.update_data(lang=lang)
    await state.set_state(EditProviderFSM.edit_model)
    await state.update_data(provider_id=provider_id, field="model")
    await callback.message.edit_text(tr(lang, "providers_edit_model"), reply_markup=edit_back_menu(provider_id, lang=lang))
    await callback.answer()


@router.callback_query(F.data.startswith("edit_prompt:"))
async def edit_prompt_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
    result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await state.update_data(lang=lang)
    await state.set_state(EditProviderFSM.edit_prompt)
    await state.update_data(provider_id=provider_id, field="system_prompt")
    await callback.message.edit_text(tr(lang, "providers_edit_system_prompt"), reply_markup=edit_back_menu(provider_id, lang=lang))
    await callback.answer()


@router.callback_query(F.data.startswith("edit_temp:"))
async def edit_temp_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
    result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await state.update_data(lang=lang)
    await state.set_state(EditProviderFSM.edit_temp)
    await state.update_data(provider_id=provider_id, field="temperature")
    await callback.message.edit_text(tr(lang, "providers_edit_temperature"), reply_markup=edit_back_menu(provider_id, lang=lang))
    await callback.answer()


@router.callback_query(F.data.startswith("edit_ctx:"))
async def edit_ctx_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])
    result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await state.update_data(lang=lang)
    await state.set_state(EditProviderFSM.edit_ctx)
    await state.update_data(provider_id=provider_id, field="context_length")
    await callback.message.edit_text(tr(lang, "providers_edit_context"), reply_markup=edit_back_menu(provider_id, lang=lang))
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
    if field == "temperature":
        try:
            new_value = float(new_value.replace(",", "."))
            if not 0.0 <= new_value <= 2.0:
                await message.answer(tr(lang, "providers_err_temp_range"))
                return
            provider.temperature = new_value
        except ValueError:
            await message.answer(tr(lang, "providers_err_temp_number"))
            return
    elif field == "context_length":
        try:
            new_value = int(new_value)
            if not 1 <= new_value <= 200:
                await message.answer(tr(lang, "providers_err_context_int"))
                return
            provider.context_length = new_value
        except ValueError:
            await message.answer(tr(lang, "providers_err_context_int"))
            return
    elif field == "system_prompt":
        provider.system_prompt = None if new_value == "-" else new_value
    elif field == "base_url":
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
    elif field == "model":
        provider.model = new_value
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
        "model": "providers_field_model",
        "system_prompt": "providers_field_system_prompt",
        "temperature": "providers_field_temperature",
        "context_length": "providers_field_context"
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


@router.message(EditProviderFSM.edit_model)
async def edit_model_save(message: Message, state: FSMContext, session: AsyncSession):
    await save_edit_field(message, state, session, "model")


@router.message(EditProviderFSM.edit_prompt)
async def edit_prompt_save(message: Message, state: FSMContext, session: AsyncSession):
    await save_edit_field(message, state, session, "system_prompt")


@router.message(EditProviderFSM.edit_temp)
async def edit_temp_save(message: Message, state: FSMContext, session: AsyncSession):
    await save_edit_field(message, state, session, "temperature")


@router.message(EditProviderFSM.edit_ctx)
async def edit_ctx_save(message: Message, state: FSMContext, session: AsyncSession):
    await save_edit_field(message, state, session, "context_length")
