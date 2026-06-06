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

router = Router()


@router.message(CommandStart(), F.chat.type.in_(('group', 'supergroup')))
async def handle_group_start(message: Message):
    await message.answer(
        "🤖 Привет! Я AI-бот этой группы.\n\n"
        "Чтобы я отвечал, упомяни меня по имени: Кен, Кенчик, Джек, Жека и т.д.\n"
        "Или ответь на моё сообщение — я тоже среагирую.\n\n"
        "Команды:\n"
        "/public — включить/выключить СВОЙ публичный режим\n"
        "/public_status — кто в группе расшарил свой API"
    )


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
        status = "✅ включён" if setting.public_mode else "❌ выключен"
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
        status = "✅ включён"

    await message.reply(
        f"Твой публичный режим: {status}.\n\n"
        f"Когда включён — другие участники могут использовать твой API "
        f"(отвечая на твои сообщения или если у них нет своего)."
    )


@router.message(Command("public_status"), F.chat.type.in_(('group', 'supergroup')))
async def public_status(message: Message, session: AsyncSession):
    group_id = message.chat.id

    result = await session.execute(
        select(GroupSetting).where(GroupSetting.group_id == group_id)
    )
    settings = result.scalars().all()

    if not settings:
        await message.reply("ℹ️ Никто в группе не включил публичный режим.")
        return

    lines = ["👥 <b>Публичный доступ в группе:</b>\n"]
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
        model_info = f" ({active_prov.model})" if active_prov else " (нет активного провайдера)"

        lines.append(f"• @{name}{model_info}")

    # Показываем и тех, у кого выключен
    off_lines = []
    for s in settings:
        if s.public_mode:
            continue
        owner_user = await session.get(User, s.owner_id)
        name = (owner_user.username or f"ID:{s.owner_telegram_id}") if owner_user else "—"
        off_lines.append(f"• @{name} — выключен")

    result_text = "\n".join(lines)
    if off_lines:
        result_text += "\n\n🔒 <i>Выключен:</i>\n" + "\n".join(off_lines)

    await message.reply(result_text, parse_mode="HTML")
