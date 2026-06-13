"""Репозиторий сообщений."""
from sqlalchemy import select
from database.repositories.base import BaseRepository
from database.models import Message


class MessageRepository(BaseRepository[Message]):
    def __init__(self, session):
        super().__init__(session, Message)

    async def get_history(
        self, user_id: int, provider_id: int,
        limit: int, chat_type: str = "dm", chat_id: int = None,
    ) -> list[Message]:
        query = select(Message).where(
            Message.user_id == user_id,
            Message.provider_id == provider_id,
            Message.chat_type == chat_type,
        )
        if chat_type == "group" and chat_id:
            query = query.where(Message.chat_id == chat_id)
        query = query.order_by(Message.id.desc()).limit(limit)
        result = await self.session.execute(query)
        messages = result.scalars().all()
        return list(reversed(messages))
