from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import User
from keyboards.menus import main_menu

router = Router()


def is_reasoning_enabled(user: User) -> bool:
    return user.show_reasoning


async def get_or_create_user(session: AsyncSession, telegram_id: int, username: str | None) -> User:
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one_or_none()

    if not user:
        user = User(telegram_id=telegram_id, username=username)
        session.add(user)
        await session.commit()
        await session.refresh(user)

    return user


@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    await get_or_create_user(session, message.from_user.id, message.from_user.username)

    await message.answer(
        "👋 Привет! Я твой персональный ИИ-пульт.\n\n"
        "Подключи любой OpenAI-совместимый провайдер и общайся с ИИ прямо здесь.\n\n"
        "Начни с ⚙️ Провайдеры → ➕ Добавить провайдера\n\n"
        "/help — список команд",
        reply_markup=main_menu()
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "<b>📖 Справка по боту</b>\n\n"
        "<b>Команды:</b>\n"
        "/start — перезапуск бота\n"
        "/help — эта справка\n"
        "/reasoning — вкл/выкл показ «мыслей» модели (DeepSeek-R1, Claude)\n"
        "/public — вкл/выкл публичный режим в группе (только владелец)\n\n"
        "<b>Кнопки:</b>\n"
        "💬 Чат — просто пиши сообщение, бот ответит\n"
        "⚙️ Провайдеры — управление AI-провайдерами\n"
        "🖥️ Вайбкодинг — создание проектов с помощью ИИ\n\n"
        "<b>Мультимодальность:</b>\n"
        "• Отправь фото — бот опишет его\n"
        "• Отправь голосовое — расшифрует и ответит\n"
        "• Отправь GIF/видео/кружок — проанализирует\n"
        "• Отправь .py/.txt/.md файл — бот прочитает и обсудит\n\n"
        "<b>В группах:</b>\n"
        "Бот отвечает на упоминания: Кен, Кенчик, Джек, Жека и их вариации.\n"
        "Ответ на сообщение бота — тоже работает.",
        parse_mode="HTML",
    )


@router.message(Command("reasoning"))
async def cmd_reasoning(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    user.show_reasoning = not user.show_reasoning
    await session.commit()

    state = "🟢 <b>включены</b>" if user.show_reasoning else "🔴 <b>выключены</b>"
    await message.answer(
        f"💭 Мысли модели {state}.\n\n"
        f"{'Теперь ты будешь видеть, как модель размышляет.' if user.show_reasoning else 'Модель будет отвечать без показа процесса размышлений.'}",
        parse_mode="HTML",
    )


@router.message(F.text == "📖 Помощь")
async def help_button(message: Message):
    await cmd_help(message)


@router.message(F.text.in_({"🔙 Назад", "❌ Отмена"}))
async def go_back(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Главное меню", reply_markup=main_menu())
