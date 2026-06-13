"""Мониторинг — /stat команда для владельца."""
from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import Command
from sqlalchemy.ext.asyncio import AsyncSession
from config import OWNER_ID
from database.repositories.ai_request_repo import AIRequestRepository
from database.repositories.user_repo import UserRepository

router = Router()


@router.message(Command("stat"))
async def cmd_stat(message: Message, session: AsyncSession):
    if message.from_user.id != OWNER_ID:
        await message.answer("⛔ Команда только для владельца.")
        return

    user_repo = UserRepository(session)
    ai_repo = AIRequestRepository(session)

    stats = await ai_repo.get_stats_today()
    errors = await ai_repo.count_errors_today()
    active_users = await user_repo.count_active_today()

    cost_usd = stats["total_cost"]
    avg_latency = stats["total_latency"] / max(stats["total_requests"], 1)

    text = (
        f"📊 <b>Статистика за 24ч</b>\n\n"
        f"👤 Активных пользователей: <b>{active_users}</b>\n"
        f"📝 Всего запросов: <b>{stats['total_requests']}</b>\n"
        f"❌ Ошибок: <b>{errors}</b>\n"
        f"🔤 Токенов in: <b>{stats['total_tokens_in']:,}</b>\n"
        f"🔤 Токенов out: <b>{stats['total_tokens_out']:,}</b>\n"
        f"💰 Стоимость: <b>${cost_usd:.6f}</b>\n"
        f"⏱ Средняя задержка: <b>{avg_latency:.2f}с</b>"
    )
    await message.answer(text, parse_mode="HTML")
