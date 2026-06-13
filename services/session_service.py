"""Сервис управления сессиями чата."""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from datetime import datetime, timezone

from database.models import ChatSession, Message


async def get_or_create_active_session(
    session: AsyncSession,
    user_id: int,
    provider_id: int,
) -> ChatSession:
    """Получить активную сессию для (user, provider).
    Если активной нет — создать новую с именем \"Новый чат\".
    """
    result = await session.execute(
        select(ChatSession).where(
            ChatSession.user_id == user_id,
            ChatSession.provider_id == provider_id,
            ChatSession.is_active == True,
        )
    )
    chat_session = result.scalar_one_or_none()

    if chat_session is None:
        chat_session = ChatSession(
            user_id=user_id,
            provider_id=provider_id,
            name="Новый чат",
            is_active=True,
        )
        session.add(chat_session)
        await session.commit()
        await session.refresh(chat_session)

    return chat_session


async def set_active_session(
    session: AsyncSession,
    user_id: int,
    provider_id: int,
    session_id: int,
) -> ChatSession:
    """Переключить активную сессию: деактивировать все,
    активировать указанную."""
    # Деактивировать все сессии этого (user, provider)
    result = await session.execute(
        select(ChatSession).where(
            ChatSession.user_id == user_id,
            ChatSession.provider_id == provider_id,
            ChatSession.is_active == True,
        )
    )
    for cs in result.scalars().all():
        cs.is_active = False

    # Активировать целевую
    target = await session.get(ChatSession, session_id)
    if target is None:
        raise ValueError(f"ChatSession #{session_id} не найдена")
    if target.user_id != user_id or target.provider_id != provider_id:
        raise ValueError("Сессия не принадлежит этому пользователю/провайдеру")

    target.is_active = True
    target.updated_at = datetime.now(timezone.utc)
    await session.commit()
    return target


async def get_user_sessions(
    session: AsyncSession,
    user_id: int,
    provider_id: int,
    page: int = 1,
    page_size: int = 5,
) -> tuple[list[ChatSession], int]:
    """Получить список сессий с пагинацией.
    Возвращает (срез сессий, всего страниц).
    Сортировка: is_active DESC, updated_at DESC."""
    # Считаем общее количество
    count_result = await session.execute(
        select(func.count(ChatSession.id)).where(
            ChatSession.user_id == user_id,
            ChatSession.provider_id == provider_id,
        )
    )
    total = count_result.scalar() or 0
    total_pages = max(1, (total + page_size - 1) // page_size)

    query = (
        select(ChatSession)
        .where(
            ChatSession.user_id == user_id,
            ChatSession.provider_id == provider_id,
        )
        .order_by(ChatSession.is_active.desc(), ChatSession.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await session.execute(query)
    sessions = result.scalars().all()

    return sessions, total_pages


async def get_session_messages(
    session: AsyncSession,
    session_id: int,
) -> list[Message]:
    """Получить все сообщения сессии, отсортированные по id."""
    result = await session.execute(
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.id.asc())
    )
    return list(result.scalars().all())


async def auto_name_session(
    session: AsyncSession,
    session_id: int,
    messages: list[Message],
) -> str:
    """Сгенерировать название сессии на основе сообщений.
    Берёт первые 50 символов первого сообщения пользователя."""
    if not messages:
        name = "Новый чат"
    else:
        first_user_msg = next((m for m in messages if m.role == "user"), None)
        if first_user_msg:
            text = first_user_msg.content.strip().replace("\n", " ")
            name = text[:50].strip()
            if len(text) > 50:
                name += "…"
        else:
            name = f"Чат #{session_id}"

    chat_session = await session.get(ChatSession, session_id)
    if chat_session and chat_session.name == "Новый чат":
        chat_session.name = name
        chat_session.updated_at = datetime.now(timezone.utc)
        await session.commit()

    return name


async def create_new_session(
    session: AsyncSession,
    user_id: int,
    provider_id: int,
) -> ChatSession:
    """Создать новую активную сессию с именем \"Новый чат\".
    Предыдущая перестаёт быть активной."""
    # Деактивировать все
    result = await session.execute(
        select(ChatSession).where(
            ChatSession.user_id == user_id,
            ChatSession.provider_id == provider_id,
            ChatSession.is_active == True,
        )
    )
    for cs in result.scalars().all():
        cs.is_active = False

    chat_session = ChatSession(
        user_id=user_id,
        provider_id=provider_id,
        name="Новый чат",
        is_active=True,
    )
    session.add(chat_session)
    await session.commit()
    await session.refresh(chat_session)
    return chat_session


async def delete_session(
    session: AsyncSession,
    session_id: int,
    user_id: int,
) -> bool:
    """Удалить сессию и все её сообщения."""
    chat_session = await session.get(ChatSession, session_id)
    if chat_session is None or chat_session.user_id != user_id:
        return False
    await session.delete(chat_session)  # cascade удалит messages
    await session.commit()
    return True


async def rename_session(
    session: AsyncSession,
    session_id: int,
    user_id: int,
    new_name: str,
) -> ChatSession | None:
    """Переименовать сессию. Проверяет принадлежность пользователю."""
    chat_session = await session.get(ChatSession, session_id)
    if chat_session is None or chat_session.user_id != user_id:
        return None
    chat_session.name = new_name.strip()[:256]
    chat_session.updated_at = datetime.now(timezone.utc)
    await session.commit()
    return chat_session
