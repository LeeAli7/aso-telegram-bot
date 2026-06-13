"""Репозиторий проектов."""
from sqlalchemy import select
from database.repositories.base import BaseRepository
from database.models import Project


class ProjectRepository(BaseRepository[Project]):
    def __init__(self, session):
        super().__init__(session, Project)

    async def get_all_for_user(self, user_id: int) -> list[Project]:
        result = await self.session.execute(
            select(Project)
            .where(Project.user_id == user_id)
            .order_by(Project.created_at.desc())
        )
        return result.scalars().all()

    async def get_by_id_for_user(self, project_id: int, user_id: int) -> Project | None:
        result = await self.session.execute(
            select(Project).where(Project.id == project_id, Project.user_id == user_id)
        )
        return result.scalar_one_or_none()
