"""Базовый репозиторий."""
from typing import TypeVar, Generic, Optional, Type
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

ModelT = TypeVar("ModelT")


class BaseRepository(Generic[ModelT]):
    def __init__(self, session: AsyncSession, model_class: Type[ModelT]):
        self.session = session
        self.model_class = model_class

    async def get(self, id: int) -> Optional[ModelT]:
        return await self.session.get(self.model_class, id)

    async def get_all(self) -> list[ModelT]:
        result = await self.session.execute(select(self.model_class))
        return result.scalars().all()

    async def add(self, instance: ModelT) -> ModelT:
        self.session.add(instance)
        await self.session.flush()
        return instance

    async def delete(self, instance: ModelT):
        await self.session.delete(instance)
        await self.session.flush()
