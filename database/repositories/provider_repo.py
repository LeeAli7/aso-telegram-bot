"""Репозиторий провайдеров."""
from sqlalchemy import select
from database.repositories.base import BaseRepository
from database.models import Provider


class ProviderRepository(BaseRepository[Provider]):
    def __init__(self, session):
        super().__init__(session, Provider)

    async def get_active_for_user(self, user_id: int) -> Provider | None:
        result = await self.session.execute(
            select(Provider).where(
                Provider.user_id == user_id,
                Provider.is_active == True,
            )
        )
        return result.scalar_one_or_none()

    async def get_all_for_user(self, user_id: int) -> list[Provider]:
        result = await self.session.execute(
            select(Provider)
            .where(Provider.user_id == user_id)
            .order_by(Provider.is_active.desc(), Provider.id)
        )
        return result.scalars().all()

    async def count_for_user(self, user_id: int) -> int:
        result = await self.session.execute(
            select(Provider).where(Provider.user_id == user_id)
        )
        return len(result.scalars().all())
