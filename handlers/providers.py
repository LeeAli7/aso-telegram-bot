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
from handlers.common import get_or_create_user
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

@router.message(F.text == "⚙️ Провайдеры")
async def providers_main(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("⚙️ Управление провайдерами:", reply_markup=providers_menu())


# ──────────────────────────────────────────────
# Добавление провайдера (FSM)
# ──────────────────────────────────────────────

@router.message(F.text == "➕ Добавить провайдера")
async def add_provider_start(message: Message, state: FSMContext):
    await state.set_state(AddProviderFSM.name)
    await message.answer(
        "Шаг 1/7 — Введи название провайдера (алиас).\n"
        "Например: OpenAI, Groq, Local Llama",
        reply_markup=back_menu()
    )


@router.message(AddProviderFSM.name)
async def add_provider_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(AddProviderFSM.base_url)
    await message.answer(
        "Шаг 2/7 — Введи Base URL провайдера.\n"
        "Например:\n"
        "• https://api.openai.com\n"
        "• https://api.groq.com/openai\n"
        "• http://localhost:11434/v1"
    )


@router.message(AddProviderFSM.base_url)
async def add_provider_url(message: Message, state: FSMContext):
    url = message.text.strip().rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        await message.answer("❌ Некорректный URL. Должен начинаться с http:// или https://\nПример: https://api.openai.com")
        return
    await state.update_data(base_url=url)
    await state.set_state(AddProviderFSM.api_key)
    await message.answer(
        "Шаг 3/7 — Введи API ключ.\n"
        "Для локального Ollama введи: ollama"
    )


@router.message(AddProviderFSM.api_key)
async def add_provider_key(message: Message, state: FSMContext):
    key = message.text.strip()
    if len(key) < 6:
        await message.answer("❌ API ключ слишком короткий (минимум 6 символов). Введи корректный ключ.")
        return
    await state.update_data(api_key=key)
    await state.set_state(AddProviderFSM.model)
    await message.answer(
        "Шаг 4/7 — Введи название модели.\n"
        "Например:\n"
        "• gpt-4o\n"
        "• llama3.2\n"
        "• mixtral-8x7b-32768"
    )


@router.message(AddProviderFSM.model)
async def add_provider_model(message: Message, state: FSMContext):
    await state.update_data(model=message.text.strip())
    await state.set_state(AddProviderFSM.system_prompt)
    await message.answer(
        "Шаг 5/7 — Введи системный промпт (необязательно).\n"
        "Или напиши «-» чтобы пропустить."
    )


@router.message(AddProviderFSM.system_prompt)
async def add_provider_system_prompt(message: Message, state: FSMContext):
    text = message.text.strip()
    prompt = None if text == "-" else text
    await state.update_data(system_prompt=prompt)
    await state.set_state(AddProviderFSM.temperature)
    await message.answer(
        "Шаг 6/7 — Введи температуру (от 0.0 до 2.0).\n"
        "Рекомендую 0.7. Чем выше — тем креативнее."
    )


@router.message(AddProviderFSM.temperature)
async def add_provider_temperature(message: Message, state: FSMContext):
    try:
        temp = float(message.text.strip().replace(",", "."))
        if not 0.0 <= temp <= 2.0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введи число от 0.0 до 2.0. Например: 0.7")
        return

    await state.update_data(temperature=temp)
    await state.set_state(AddProviderFSM.context_length)
    await message.answer(
        "Шаг 7/7 — Сколько последних сообщений помнить?\n"
        "Рекомендую 20. Больше = дольше и дороже."
    )


@router.message(AddProviderFSM.context_length)
async def add_provider_context_length(message: Message, state: FSMContext, session: AsyncSession):
    try:
        ctx = int(message.text.strip())
        if ctx < 1 or ctx > 200:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введи целое число от 1 до 200. Например: 20")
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
        f"✅ Провайдер «{data['name']}» добавлен!\n"
        f"Модель: {data['model']}\n"
        f"{'🟢 Сделан активным (первый провайдер)' if is_active else ''}",
        reply_markup=main_menu()
    )


# ──────────────────────────────────────────────
# Список провайдеров
# ──────────────────────────────────────────────

@router.message(F.text == "📋 Мои провайдеры")
async def list_providers(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    result = await session.execute(
        select(Provider).where(Provider.user_id == user.id)
    )
    providers = result.scalars().all()

    if not providers:
        await message.answer(
            "У тебя пока нет провайдеров.\nНажми ➕ Добавить провайдера",
            reply_markup=providers_menu()
        )
        return

    await message.answer(
        "📋 Твои провайдеры:\nВыбери для управления:",
        reply_markup=providers_list_inline(providers, action="manage")
    )


@router.callback_query(F.data.startswith("manage:"))
async def manage_provider(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])

    result = await session.execute(select(Provider).where(Provider.id == provider_id))
    provider = result.scalar_one_or_none()

    if not provider:
        await callback.answer("Провайдер не найден", show_alert=True)
        return

    status = "🟢 Активный" if provider.is_active else "⚪ Неактивный"
    text = (
        f"<b>{provider.name}</b>\n"
        f"Статус: {status}\n"
        f"URL: <code>{provider.base_url}</code>\n"
        f"Модель: <code>{provider.model}</code>\n"
        f"Температура: {provider.temperature}\n"
        f"Контекст: {provider.context_length} сообщений\n"
        f"Системный промпт: {'есть' if provider.system_prompt else 'нет'}"
    )

    await callback.message.edit_text(
        text,
        reply_markup=provider_actions_inline(provider_id),
        parse_mode="HTML"
    )
    await callback.answer()


# ──────────────────────────────────────────────
# Переключение активного провайдера
# ──────────────────────────────────────────────

@router.message(F.text == "🔄 Переключить провайдера")
async def switch_provider_menu(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)

    result = await session.execute(
        select(Provider).where(Provider.user_id == user.id)
    )
    providers = result.scalars().all()

    if not providers:
        await message.answer("У тебя пока нет провайдеров.")
        return

    await message.answer(
        "Выбери активного провайдера:",
        reply_markup=providers_list_inline(providers, action="switch")
    )


@router.callback_query(F.data.startswith("switch:"))
async def switch_provider(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])

    result = await session.execute(select(Provider).where(Provider.id == provider_id))
    provider = result.scalar_one_or_none()

    if not provider:
        await callback.answer("Провайдер не найден", show_alert=True)
        return

    # Снимаем флаг у всех провайдеров пользователя
    all_result = await session.execute(
        select(Provider).where(Provider.user_id == provider.user_id)
    )
    for p in all_result.scalars().all():
        p.is_active = (p.id == provider_id)

    await session.commit()

    await callback.message.edit_text(
        f"✅ Теперь активен: <b>{provider.name}</b> ({provider.model})",
        parse_mode="HTML"
    )
    await callback.answer(f"Переключено на {provider.name}")


# ──────────────────────────────────────────────
# Удаление провайдера (с подтверждением)
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("delete:"))
async def delete_provider_confirm(callback: CallbackQuery):
    provider_id = int(callback.data.split(":")[1])

    await callback.message.edit_text(
        "⚠️ Удалить этого провайдера и всю его историю сообщений?",
        reply_markup=confirm_delete_inline(provider_id)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_delete:"))
async def delete_provider_execute(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])

    result = await session.execute(select(Provider).where(Provider.id == provider_id))
    provider = result.scalar_one_or_none()

    if not provider:
        await callback.answer("Провайдер уже удалён", show_alert=True)
        return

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
                f"🗑 Провайдер «{name}» удалён.\n"
                f"🟢 Активным стал: {next_provider.name}"
            )
            await callback.answer()
            return

    await callback.message.edit_text(f"🗑 Провайдер «{name}» удалён.")
    await callback.answer()


# ──────────────────────────────────────────────
# Очистка истории провайдера
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("clear_history:"))
async def clear_provider_history(callback: CallbackQuery, session: AsyncSession):
    provider_id = int(callback.data.split(":")[1])

    await session.execute(
        sql_delete(DbMessage).where(DbMessage.provider_id == provider_id)
    )
    await session.commit()

    await callback.answer("✅ История очищена", show_alert=True)


# ──────────────────────────────────────────────
# Конец хендлеров провайдеров
# ──────────────────────────────────────────────


# ──────────────────────────────────────────────
# Редактирование провайдера
# ──────────────────────────────────────────────

@router.callback_query(F.data.startswith("edit:"))
async def edit_provider_start(callback: CallbackQuery):
    provider_id = int(callback.data.split(":")[1])
    await callback.message.edit_text(
        "✏️ Выбери, что хочешь изменить:",
        reply_markup=edit_provider_menu(provider_id)
    )
    await callback.answer()



@router.callback_query(F.data.startswith("edit_name:"))
async def edit_name_start(callback: CallbackQuery, state: FSMContext):
    provider_id = int(callback.data.split(":")[1])
    await state.set_state(EditProviderFSM.edit_name)
    await state.update_data(provider_id=provider_id, field="name")
    await callback.message.edit_text("Введи новое название провайдера:", reply_markup=edit_back_menu(provider_id))
    await callback.answer()


@router.callback_query(F.data.startswith("edit_url:"))
async def edit_url_start(callback: CallbackQuery, state: FSMContext):
    provider_id = int(callback.data.split(":")[1])
    await state.set_state(EditProviderFSM.edit_url)
    await state.update_data(provider_id=provider_id, field="base_url")
    await callback.message.edit_text("Введи новый Base URL:", reply_markup=edit_back_menu(provider_id))
    await callback.answer()


@router.callback_query(F.data.startswith("edit_key:"))
async def edit_key_start(callback: CallbackQuery, state: FSMContext):
    provider_id = int(callback.data.split(":")[1])
    await state.set_state(EditProviderFSM.edit_key)
    await state.update_data(provider_id=provider_id, field="api_key")
    await callback.message.edit_text("Введи новый API ключ:", reply_markup=edit_back_menu(provider_id))
    await callback.answer()


@router.callback_query(F.data.startswith("edit_model:"))
async def edit_model_start(callback: CallbackQuery, state: FSMContext):
    provider_id = int(callback.data.split(":")[1])
    await state.set_state(EditProviderFSM.edit_model)
    await state.update_data(provider_id=provider_id, field="model")
    await callback.message.edit_text("Введи название модели:", reply_markup=edit_back_menu(provider_id))
    await callback.answer()


@router.callback_query(F.data.startswith("edit_prompt:"))
async def edit_prompt_start(callback: CallbackQuery, state: FSMContext):
    provider_id = int(callback.data.split(":")[1])
    await state.set_state(EditProviderFSM.edit_prompt)
    await state.update_data(provider_id=provider_id, field="system_prompt")
    await callback.message.edit_text("Введи системный промпт (или '-' чтобы удалить):", reply_markup=edit_back_menu(provider_id))
    await callback.answer()


@router.callback_query(F.data.startswith("edit_temp:"))
async def edit_temp_start(callback: CallbackQuery, state: FSMContext):
    provider_id = int(callback.data.split(":")[1])
    await state.set_state(EditProviderFSM.edit_temp)
    await state.update_data(provider_id=provider_id, field="temperature")
    await callback.message.edit_text("Введи температуру (от 0.0 до 2.0):", reply_markup=edit_back_menu(provider_id))
    await callback.answer()


@router.callback_query(F.data.startswith("edit_ctx:"))
async def edit_ctx_start(callback: CallbackQuery, state: FSMContext):
    provider_id = int(callback.data.split(":")[1])
    await state.set_state(EditProviderFSM.edit_ctx)
    await state.update_data(provider_id=provider_id, field="context_length")
    await callback.message.edit_text("Введи количество сообщений в контексте (1-200):", reply_markup=edit_back_menu(provider_id))
    await callback.answer()


async def save_edit_field(message: Message, state: FSMContext, session: AsyncSession, field: str):
    """Сохранение отредактированного поля."""
    data = await state.get_data()
    provider_id = data["provider_id"]
    new_value = message.text.strip()

    result = await session.execute(select(Provider).where(Provider.id == provider_id))
    provider = result.scalar_one_or_none()

    if not provider:
        await message.answer("Провайдер не найден.", reply_markup=main_menu())
        await state.clear()
        return

    # Валидация и сохранение
    if field == "temperature":
        try:
            new_value = float(new_value.replace(",", "."))
            if not 0.0 <= new_value <= 2.0:
                await message.answer("❌ Температура должна быть от 0.0 до 2.0")
                return
            provider.temperature = new_value
        except ValueError:
            await message.answer("❌ Введи число от 0.0 до 2.0")
            return
    elif field == "context_length":
        try:
            new_value = int(new_value)
            if not 1 <= new_value <= 200:
                await message.answer("❌ Введи число от 1 до 200")
                return
            provider.context_length = new_value
        except ValueError:
            await message.answer("❌ Введи целое число от 1 до 200")
            return
    elif field == "system_prompt":
        provider.system_prompt = None if new_value == "-" else new_value
    elif field == "base_url":
        parsed = urlparse(new_value.rstrip("/"))
        if parsed.scheme not in ("http", "https"):
            await message.answer("❌ Некорректный URL. Должен начинаться с http:// или https://")
            return
        provider.base_url = new_value.rstrip("/")
    elif field == "api_key":
        if len(new_value) < 6:
            await message.answer("❌ API ключ слишком короткий (минимум 6 символов).")
            return
        provider.set_api_key(new_value)
    elif field == "model":
        provider.model = new_value
    elif field == "name":
        provider.name = new_value

    await session.commit()
    await state.clear()

    field_names = {
        "name": "Название",
        "base_url": "Base URL",
        "api_key": "API ключ",
        "model": "Модель",
        "system_prompt": "Системный промпт",
        "temperature": "Температура",
        "context_length": "Контекст"
    }

    await message.answer(
        f"✅ {field_names.get(field, field)} обновлено!",
        reply_markup=main_menu()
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
