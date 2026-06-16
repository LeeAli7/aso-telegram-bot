"""
Хендлер для групповых чатов.
- /start в группе — приветственное сообщение
- /public — включить/выключить СВОЙ публичный режим (любой участник)
- /public_status — посмотреть кто в группе с включённым public
Основная обработка сообщений групп — в chat.py (should_respond_in_group).
"""

from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import User, Provider, GroupSetting
from handlers.common import get_or_create_user
from services.translations import tr

router = Router()


@router.message(CommandStart(), F.chat.type.in_(('group', 'supergroup')))
async def handle_group_start(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    await message.answer(tr(user, "group_start"))


@router.message(Command("public"), F.chat.type.in_(('group', 'supergroup')))
async def toggle_public_mode(message: Message, session: AsyncSession):
    if not message.from_user:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    group_id = message.chat.id

    # Ищем существующую настройку этого пользователя в этой группе
    result = await session.execute(
        select(GroupSetting).where(
            GroupSetting.group_id == group_id,
            GroupSetting.owner_id == user.id,
        )
    )
    setting = result.scalar_one_or_none()

    if setting:
        setting.public_mode = not setting.public_mode
        await session.commit()
        status = tr(user, "public_on") if setting.public_mode else tr(user, "public_off")
    else:
        # Создаём новую настройку
        setting = GroupSetting(
            group_id=group_id,
            public_mode=True,
            owner_id=user.id,
            owner_telegram_id=message.from_user.id,
        )
        session.add(setting)
        await session.commit()
        status = tr(user, "public_on")

    await message.reply(
        tr(user, "group_public_status", status=status),
    )


@router.message(Command("public_status"), F.chat.type.in_(('group', 'supergroup')))
async def public_status(message: Message, session: AsyncSession):
    group_id = message.chat.id
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = user.language or "ru"

    result = await session.execute(
        select(GroupSetting).where(GroupSetting.group_id == group_id)
    )
    settings = result.scalars().all()

    if not settings:
        await message.reply(tr(lang, "group_public_nobody"))
        return

    lines = [tr(lang, "group_public_title") + "\n"]
    for s in settings:
        if not s.public_mode:
            continue
        # Получаем инфу о пользователе и его активном провайдере
        owner_user = await session.get(User, s.owner_id)
        name = (owner_user.username or f"ID:{s.owner_telegram_id}") if owner_user else f"ID:{s.owner_telegram_id}"

        prov_result = await session.execute(
            select(Provider).where(Provider.user_id == s.owner_id, Provider.is_active == True)
        )
        active_prov = prov_result.scalar_one_or_none()
        model_info = f" ({active_prov.model})" if active_prov else tr(lang, "group_public_no_provider")

        lines.append(f"• @{name}{model_info}")

    # Показываем и тех, у кого выключен
    off_lines = []
    for s in settings:
        if s.public_mode:
            continue
        owner_user = await session.get(User, s.owner_id)
        name = (owner_user.username or f"ID:{s.owner_telegram_id}") if owner_user else "—"
        off_lines.append(f"• @{name} — {tr(lang, 'public_disabled')}")

    result_text = "\n".join(lines)
    if off_lines:
        result_text += "\n\n" + tr(lang, "group_public_disabled_label") + "\n" + "\n".join(off_lines)

    await message.reply(result_text, parse_mode="HTML")
