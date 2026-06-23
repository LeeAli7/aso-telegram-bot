import time
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery
from aiogram.filters import StateFilter, CommandStart, Command
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import User
from keyboards.menus import main_menu, settings_menu, language_menu, multimodal_choice_menu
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
        # Merge в текущую сессию — иначе изменения не отслеживаются
        return await session.merge(cached)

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


def is_savereasoning_enabled(user: User) -> bool:
    """Сохранять ли размышления модели в тексте ответа (вместо удаления после показа)."""
    return user.safe_thinking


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
            reply_markup=language_menu("ru", show_back=False),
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
        reply_markup=language_menu(lang)
    )


@router.message(StateFilter(None), F.text.in_({"Мультимодальность", "Multimodal"}))
async def cmd_multimodal_settings(message: Message, session: AsyncSession):
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await message.answer(
        tr(lang, "multimodal_title"),
        parse_mode="HTML",
        reply_markup=multimodal_choice_menu(lang),
    )


@router.message(StateFilter(None), F.text == "Русский")
async def set_lang_ru(message: Message, session: AsyncSession, state: FSMContext):
    await _set_language_from_menu(message, session, "ru", state)


@router.message(StateFilter(None), F.text == "English")
async def set_lang_en(message: Message, session: AsyncSession, state: FSMContext):
    await _set_language_from_menu(message, session, "en", state)


async def _set_language_from_menu(
    message: Message, session: AsyncSession, new_lang: str, state: FSMContext
):
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()
    if not user:
        # Новый пользователь — создаём
        user = User(
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            language=new_lang,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        await state.clear()
        await message.answer(
            tr(new_lang, "start_existing"),
            parse_mode="HTML",
            reply_markup=main_menu(new_lang),
        )
        return

    user.language = new_lang
    await session.commit()
    _invalidate_user_cache(message.from_user.id)

    await state.update_data(back_target="language_set")
    await message.answer(
        tr(new_lang, "lang_changed"),
        reply_markup=settings_menu(new_lang),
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
        _invalidate_user_cache(callback.from_user.id)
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
    from config import BOT_NAME
    return tr(lang, "help_text").format(bot_name=BOT_NAME)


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
    session.add(user)
    await session.commit()
    _invalidate_user_cache(message.from_user.id)

    lang = _get_user_lang(user)
    if user.show_reasoning:
        await message.answer(tr(lang, "reasoning_enabled"), parse_mode="HTML")
    else:
        await message.answer(tr(lang, "reasoning_disabled"), parse_mode="HTML")


@router.message(Command("savereasoning"))
async def cmd_savereasoning(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    user.safe_thinking = not user.safe_thinking
    session.add(user)
    await session.commit()
    _invalidate_user_cache(message.from_user.id)

    lang = _get_user_lang(user)
    if user.safe_thinking:
        await message.answer(tr(lang, "savereasoning_enabled"), parse_mode="HTML")
    else:
        await message.answer(tr(lang, "savereasoning_disabled"), parse_mode="HTML")


# ── Квота и подписка ──────────────────────────────


@router.message(Command("quota"))
async def cmd_quota(message: Message, session: AsyncSession):
    """Показывает статус квоты для системного провайдера."""
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)

    from services.system_provider import get_system_provider, get_quota_status
    provider = await get_system_provider(session)
    if not provider:
        await message.answer(tr(lang, "system_no_provider"))
        return

    status = await get_quota_status(session, user.id, provider.id, lang=lang)
    text = (
        f"{tr(lang, 'quota_title')}\n"
        f"{tr(lang, 'quota_used', used=status['used'], limit=status['limit'])}\n"
        f"{tr(lang, 'quota_remaining', remaining=status['remaining'])}\n"
        f"{tr(lang, 'quota_reset_in', time=status['reset_in'])}\n"
    )
    if status['has_subscription']:
        text += tr(lang, 'quota_sub_active', date=status['subscription_expires'])
    else:
        text += tr(lang, 'quota_no_sub')

    await message.answer(text, parse_mode="HTML")


@router.message(Command("subscribe"))
async def cmd_subscribe(message: Message, state: FSMContext, session: AsyncSession):
    """Оформление подписки за Telegram Stars."""
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)

    from services.system_provider import (
        get_system_provider, get_quota_status,
        SUBSCRIPTION_PRICE_STARS, SUBSCRIPTION_DAYS,
    )
    provider = await get_system_provider(session)
    if not provider:
        await message.answer(tr(lang, "system_no_provider"))
        return

    status = await get_quota_status(session, user.id, provider.id, lang=lang)
    has_sub = status.get("has_subscription")
    expires = status.get("subscription_expires")

    if has_sub and expires:
        await message.answer(
            tr(lang, "subscribe_active", date=expires)
        )
        return

    prices = [LabeledPrice(label=tr(lang, "subscribe_invoice_title"), amount=SUBSCRIPTION_PRICE_STARS)]
    await message.answer_invoice(
        title=tr(lang, "subscribe_invoice_title"),
        description=tr(lang, "subscribe_invoice_desc", days=SUBSCRIPTION_DAYS),
        provider_token="",  # для Telegram Stars оставляем пустым
        currency="XTR",  # Telegram Stars
        prices=prices,
        payload=f"sub:{user.id}:{provider.id}",
    )


@router.pre_checkout_query()
async def pre_checkout_handler(pre_checkout_q: PreCheckoutQuery, session: AsyncSession):
    """Автоматически подтверждаем платёж."""
    from aiogram.types import PreCheckoutQuery
    await pre_checkout_q.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment_handler(message: Message, session: AsyncSession):
    """Активируем подписку после успешной оплаты."""
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = _get_user_lang(user)

    from services.system_provider import get_system_provider, activate_subscription
    provider = await get_system_provider(session)
    if not provider:
        return

    await activate_subscription(session, user.id, provider.id)
    await message.answer(tr(lang, "subscribe_activated"))


# ── Навигация ──────────────────────────────────────


@router.message(StateFilter(None), F.text.in_({"← Настройки", "← Settings"}))
async def back_to_settings(message: Message, session: AsyncSession):
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await message.answer(
        tr(lang, "settings_title"),
        parse_mode="HTML",
        reply_markup=settings_menu(lang)
    )


@router.message(F.text.in_({"Назад", "Отмена", "Back", "Cancel"}))
async def go_back(message: Message, state: FSMContext, session: AsyncSession):
    await state.clear()
    result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = result.scalar_one_or_none()
    lang = _get_user_lang(user)
    await message.answer(tr(lang, "main_menu"), reply_markup=main_menu(lang))
