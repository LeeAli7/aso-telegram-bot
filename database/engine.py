from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import text
from database.models import Base
from config import DATABASE_URL, DATABASE_DRIVER, OLD_DATABASE_PATH, DATABASE_DIR
import os
import shutil
import logging

logger = logging.getLogger(__name__)

_engine_kwargs = dict(
    echo=False,
    pool_pre_ping=True,
)

# pool_size/max_overflow only for PostgreSQL
if DATABASE_DRIVER == "postgresql":
    _engine_kwargs["pool_size"] = 20
    _engine_kwargs["max_overflow"] = 10

# SQLite's do_ping() triggers MissingGreenlet in async mode
if DATABASE_DRIVER != "postgresql":
    _engine_kwargs["pool_pre_ping"] = False

engine = create_async_engine(DATABASE_URL, **_engine_kwargs)

# Включаем WAL mode для SQLite — быстрее параллельное чтение
async def _set_sqlite_pragmas():
    if DATABASE_DRIVER == "sqlite":
        async with engine.connect() as conn:
            await conn.execute(text("PRAGMA journal_mode=WAL"))
            await conn.execute(text("PRAGMA synchronous=NORMAL"))

AsyncSessionFactory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False
)


async def init_db():
    # Создаём директорию для БД (за пределами OneDrive)
    os.makedirs(DATABASE_DIR, exist_ok=True)

    # Авто-миграция БД: если старый файл (на OneDrive) существует,
    # а нового (в LOCALAPPDATA) ещё нет — копируем
    old_exists = os.path.isfile(OLD_DATABASE_PATH)
    if old_exists:
        new_exists = os.path.isfile(os.path.join(DATABASE_DIR, "bot.db"))
        if not new_exists:
            shutil.copy2(OLD_DATABASE_PATH, os.path.join(DATABASE_DIR, "bot.db"))
            logger.info("Migrated database from OneDrive to %s", DATABASE_DIR)
        # Оставляем старый файл на месте — на случай отката

    await _set_sqlite_pragmas()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Добавляем колонку language если её нет (миграция)
        try:
            await conn.execute(text("ALTER TABLE users ADD COLUMN language VARCHAR(5) DEFAULT 'ru'"))
        except Exception:
            pass  # колонка уже существует

        # Миграция: supports_* в providers
        for col in ["supports_vision", "supports_stt", "supports_tts", "supports_documents"]:
            try:
                await conn.execute(text(f"ALTER TABLE providers ADD COLUMN {col} BOOLEAN DEFAULT 0"))
            except Exception:
                pass

        # Миграция: supports_web_search в models
        try:
            await conn.execute(text("ALTER TABLE models ADD COLUMN supports_web_search BOOLEAN DEFAULT 0"))
        except Exception:
            pass

        # Миграция: modality_providers — vision→photo
        try:
            await conn.execute(text("UPDATE modality_providers SET modality='photo' WHERE modality='vision'"))
        except Exception:
            pass

        # Миграция: modality_providers — documents→video
        try:
            await conn.execute(text("UPDATE modality_providers SET modality='video' WHERE modality='documents'"))
        except Exception:
            pass


async def dispose_db():
    await engine.dispose()

