from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import text
from database.models import Base
from config import DATABASE_URL, DATABASE_DRIVER

_engine_kwargs = dict(
    echo=False,
    pool_pre_ping=True,
)

# pool_size/max_overflow only for PostgreSQL
if DATABASE_DRIVER == "postgresql":
    _engine_kwargs["pool_size"] = 20
    _engine_kwargs["max_overflow"] = 10

engine = create_async_engine(DATABASE_URL, **_engine_kwargs)

AsyncSessionFactory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False
)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Добавляем колонку language если её нет (миграция)
        try:
            await conn.execute(text("ALTER TABLE users ADD COLUMN language VARCHAR(5) DEFAULT 'ru'"))
        except Exception:
            pass  # колонка уже существует


async def dispose_db():
    await engine.dispose()

