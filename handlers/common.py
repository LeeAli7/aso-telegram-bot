import time
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import StateFilter, CommandStart, Command
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import User
from keyboards.menus import main_menu, settings_menu, language_inline, multimodal_menu
from services.translations import tr

router = Router()

# In-memory кеш User: {telegram_id: (User, timestamp)}
_user_cache: dict[int, tuple[User, float]] = {}
_USER_CACHE_TTL = 30.0


def _cached_user(telegram_id: int) -> User | None:
    entry = _user_cache.get(telegram_id)
    if entry and time.time() - entry[1] < _USER_CACHE_TTL:
        return entry[0]
    return None


def _invalidate_user_cache(telegram_id: int):
    _user_cache.pop(telegram_id, None)


async def get_or_create_user(
    session: AsyncSession, telegram_id: int, username: str | None,
    language: str = "ru",
) -> User:
    cached = _cached_user(telegram_id)
    if cached is not None:
        return cached

    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one_or_none()

    if not user:
        user = User(telegram_id=telegram_id, username=username, language=language)
        session.add(user)
        await session.commit()
        await session.refresh(user)

    _user_cache[telegram_id] = (user, time.time())
    return user


def is_reasoning_enabled(user: User) -> bool:
    return user.show_reasoning


def _get_user_lang(user: User | None) -> str:
    return user.language if user and user.language else "ru"


@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()

    if not user:
        # Новый пользователь — спрашиваем язык
        await message.answer(
            tr("ru", "start_first"),
            parse_mode="HTML",
            reply_markup=language_inline("ru")
        )
        return

    lang = _get_user_lang(user)
    await message.answer(
        tr(lang, "start_existing"),
        parse_mode="HTML",
        reply_markup=main_menu(lang)
    )


# ── Настройки ──────────────────────────────────────────────


@router.message(StateFilter(None), F.text.in_({"Настройки", "Settings"}))
async def cmd_settings(message: Message, session: AsyncSession):
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await message.answer(
        tr(lang, "settings_title"),
        parse_mode="HTML",
        reply_markup=settings_menu(lang)
    )


@router.message(StateFilter(None), F.text.in_({"Язык", "Language"}))
async def cmd_language(message: Message, session: AsyncSession):
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await message.answer(
        tr(lang, "language_title"),
        parse_mode="HTML",
        reply_markup=language_inline(lang)
    )


@router.message(StateFilter(None), F.text.in_({"Мультимодальность", "Multimodal"}))
async def cmd_multimodal_settings(message: Message, session: AsyncSession):
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await message.answer(
        tr(lang, "multimodal_title"),
        parse_mode="HTML",
        reply_markup=multimodal_menu(lang)
    )


@router.callback_query(F.data.startswith("lang_set:"))
async def set_language(callback: CallbackQuery, session: AsyncSession):
    new_lang = callback.data.split(":")[1]
    result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = result.scalar_one_or_none()

    if user:
        # Существующий пользователь — меняем язык
        user.language = new_lang
        await session.commit()
        await callback.answer(tr(new_lang, "lang_changed"), show_alert=False)
        await callback.message.edit_reply_markup(reply_markup=None)
        # Обновлённое меню настроек
        await callback.message.answer(
            tr(new_lang, "settings_title"),
            parse_mode="HTML",
            reply_markup=settings_menu(new_lang)
        )
    else:
        # Новый пользователь — создаём и показываем главное меню
        user = User(
            telegram_id=callback.from_user.id,
            username=callback.from_user.username,
            language=new_lang,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        await callback.answer()
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            tr(new_lang, "start_existing"),
            parse_mode="HTML",
            reply_markup=main_menu(new_lang)
        )


# ── Справка ────────────────────────────────────────────────


def _help_text(lang: str) -> str:
    if lang == "en":
        return (
            "<b>@aiAsobot Help</b>\n\n"
            "<b>Main Menu</b>\n"
            "Chat — talk to AI\n"
            "Settings — providers, language\n"
            "Vibe Coding — create projects with AI\n"
            "Help — this help\n\n"
            "<b>In Chat Mode</b>\n"
            "Clear history — delete current session history\n"
            "Sessions — view, switch, rename sessions\n"
            "New chat — start a clean dialog\n"
            "Compare — compare responses from multiple providers\n"
            "Home — return to main menu\n\n"
            "<b>Compare Mode</b>\n"
            "Select 2+ providers, send a message — get responses from each.\n"
            "«Cancel» stops waiting and shows ready responses.\n"
            "«Switch providers» — back to selection.\n"
            "«Exit comparison» — return to chat.\n\n"
            "<b>Vibe Coding Mode</b>\n"
            "New project — create a project\n"
            "My projects — list and manage projects\n"
            "File tree — project structure\n"
            "Terminal — run commands in the project\n"
            "Run — execute Python file\n\n"
            "<b>Multimodal</b>\n"
            "• Send a photo — the bot will describe it\n"
            "• Send voice — transcribes and responds\n"
            "• Send GIF/video — analyzes\n"
            "• Send .py/.txt/.md file — reads and discusses\n\n"
            "<b>In Groups</b>\n"
            "The bot replies to mentions.\n\n"
            "<b>Commands</b>\n"
            "/start — restart bot\n"
            "/help — this help\n"
            "/reasoning — toggle model thinking display\n"
            "/public — toggle public mode in group\n"
            "/rename &lt;name&gt; — rename current session"
        )
    return (
        "<b>Справка по боту @aiAsobot</b>\n\n"
        "<b>Главное меню</b>\n"
        "Чат — начать общение с ИИ\n"
        "Настройки — провайдеры, язык\n"
        "Вайбкодинг — создание проектов с помощью ИИ\n"
        "Помощь — эта справка\n\n"
        "<b>В режиме чата</b>\n"
        "Очистить историю — удалить историю текущей сессии\n"
        "Сессии — просмотр, переключение, переименование сессий\n"
        "Новый чат — начать чистый диалог\n"
        "Сравнить — сравнить ответы нескольких провайдеров на один запрос\n"
        "Главная — вернуться в главное меню\n\n"
        "<b>Режим сравнения</b>\n"
        "Выбери 2+ провайдера, отправь сообщение — получишь ответы от каждого.\n"
        "Кнопка «Прервать» останавливает ожидание и показывает готовые ответы.\n"
        "«Сменить провайдеров» — вернуться к выбору.\n"
        "«Выйти из сравнения» — выход в чат.\n\n"
        "<b>В режиме вайбкодинга</b>\n"
        "Новый проект — создать проект (название + промпт)\n"
        "Мои проекты — список и управление проектами\n"
        "Дерево файлов — структура проекта\n"
        "Терминал — запуск команд в проекте\n"
        "Запустить — выполнить Python-файл\n\n"
        "<b>Мультимодальность</b>\n"
        "• Отправь фото — бот опишет его\n"
        "• Отправь голосовое — расшифрует и ответит\n"
        "• Отправь GIF/видео/кружок — проанализирует\n"
        "• Отправь .py/.txt/.md файл — прочитает и обсудит\n\n"
        "<b>В группах</b>\n"
        "Бот отвечает на упоминания.\n\n"
        "<b>Команды</b>\n"
        "/start — перезапуск бота\n"
        "/help — эта справка\n"
        "/reasoning — вкл/выкл показ «мыслей» модели\n"
        "/public — вкл/выкл публичный режим в группе\n"
        "/rename &lt;название&gt; — переименовать текущую сессию"
    )


@router.message(Command("help"))
async def cmd_help(message: Message, session: AsyncSession):
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await message.answer(
        _help_text(lang),
        parse_mode="HTML",
    )


@router.message(F.text.in_({"Помощь", "Help"}))
async def help_button(message: Message, session: AsyncSession):
    await cmd_help(message, session)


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


# ── Навигация ──────────────────────────────────────────────


@router.message(F.text.in_({"Назад", "❌ Отмена", "Back", "❌ Cancel"}))
async def go_back(message: Message, state: FSMContext, session: AsyncSession):
    await state.clear()
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await message.answer("Главное меню", reply_markup=main_menu(lang))
