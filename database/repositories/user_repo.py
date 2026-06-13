"""Репозиторий пользователей."""
from sqlalchemy import select
from database.repositories.base import BaseRepository
from database.models import User


class UserRepository(BaseRepository[User]):
    def __init__(self, session):
        super().__init__(session, User)

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        result = await self.session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def get_or_create(self, telegram_id: int, username: str | None = None) -> User:
        user = await self.get_by_telegram_id(telegram_id)
        if user:
            if username and user.username != username:
                user.username = username
                await self.session.flush()
            return user
        user = User(telegram_id=telegram_id, username=username)
        self.session.add(user)
        await self.session.flush()
        return user

    async def count_active_today(self) -> int:
        from datetime import datetime, timezone, timedelta
        start = datetime.now(timezone.utc) - timedelta(hours=24)
        from database.models import Message
        result = await self.session.execute(
            select(User.telegram_id)
            .join(Message, Message.user_id == User.id)
            .where(Message.created_at >= start)
            .distinct()
        )
        return len(result.all())
