import asyncio
import logging
import sys
import os

# Подхватываем site-packages из .venv (обходим лаунчер uv)
_venv_sp = os.path.join(os.path.dirname(__file__), ".venv", "Lib", "site-packages")
if os.path.isdir(_venv_sp) and _venv_sp not in sys.path:
    sys.path.insert(0, _venv_sp)

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN, get_encryption_key, ensure_workspaces_dir, REDIS_ENABLED
from database.engine import init_db, dispose_db
from database.session import async_session as db_async_session
from middlewares.db import DbSessionMiddleware
from handlers.common import router as common_router
from handlers.providers import router as providers_router
from handlers.vibe import router as vibe_router
from handlers.multimodal import router as multimodal_router
from handlers.multimodal_settings import router as multimodal_settings_router
from handlers.models import router as models_router
from handlers.chat import router as chat_router
from handlers.group_chat import router as group_chat_router
from handlers.sessions import router as sessions_router
from handlers.monitoring import router as monitoring_router
from handlers.orchestrator import router as orchestrator_router
from services.crypto import init_crypto

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

MUTEX_NAME = "Global\\z-isxod-bot-mutex-8768499080"
_BOT_MUTEX_HANDLE = None


def _try_acquire_mutex() -> bool:
    """Windows: именованный мьютекс — если дубль есть, выходим."""
    global _BOT_MUTEX_HANDLE
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        err = ctypes.GetLastError()
        if mutex and err == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(mutex)
            logger.warning("Duplicate bot detected (mutex exists), shutting down")
            return False
        _BOT_MUTEX_HANDLE = mutex
        logger.info("Mutex acquired (handle=%d, error=%d)", mutex, err)
        return True
    except Exception as e:
        logger.warning("Mutex check failed: %s, continuing", e)
        return True


async def main():
    # Мьютекс — если дубликат, выходим сразу
    if not _try_acquire_mutex():
        logger.warning("Another bot instance is running, shutting down")
        return

    ensure_workspaces_dir()
    init_crypto(get_encryption_key())

    from services.vibe import cleanup_orphans
    cleanup_orphans()
    logger.info("Orphan processes cleaned")

    await init_db()
    logger.info("База данных инициализирована")

    # Миграция: добавляем новые колонки для существующей БД
    async with db_async_session() as mig_session:
        from sqlalchemy import text as sa_text
        for stmt in [
            "ALTER TABLE providers ADD COLUMN is_system BOOLEAN DEFAULT 0",
            "ALTER TABLE models ADD COLUMN fake_name VARCHAR(64)",
            "ALTER TABLE models ADD COLUMN system_prompt_hidden TEXT",
            "ALTER TABLE models ADD COLUMN is_system BOOLEAN DEFAULT 0",
            "ALTER TABLE users ADD COLUMN safe_thinking BOOLEAN DEFAULT 0",
        ]:
            try:
                await mig_session.execute(sa_text(stmt))
                await mig_session.commit()
            except Exception:
                await mig_session.rollback()  # колонка уже существует

    # Создаём системного провайдера Aso Command
    from services.system_provider import ensure_system_provider
    async with db_async_session() as session:
        await ensure_system_provider(session)
    logger.info("Системный провайдер готов")

    # Redis (опционально) — выбор storage для FSM
    if REDIS_ENABLED:
        from aiogram.fsm.storage.redis import RedisStorage
        from services.redis_storage import get_redis
        try:
            r = await get_redis()
            await r.ping()
            logger.info("Redis подключён, использую RedisStorage")
            storage = RedisStorage(r)
        except Exception as e:
            logger.warning("Redis недоступен: %s. Используется MemoryStorage.", e)
            storage = MemoryStorage()
    else:
        storage = MemoryStorage()

    bot = Bot(token=BOT_TOKEN)
    bot_info = await bot.get_me()
    logger.info("Bot username: @%s", bot_info.username)

    dp = Dispatcher(storage=storage)
    dp.workflow_data["bot_username"] = f"@{bot_info.username}"

    dp.message.middleware(DbSessionMiddleware())
    dp.callback_query.middleware(DbSessionMiddleware())

    dp.include_router(common_router)
    dp.include_router(providers_router)
    dp.include_router(vibe_router)
    dp.include_router(multimodal_router)
    dp.include_router(multimodal_settings_router)
    dp.include_router(models_router)
    dp.include_router(orchestrator_router)
    dp.include_router(sessions_router)
    dp.include_router(chat_router)
    dp.include_router(group_chat_router)
    dp.include_router(monitoring_router)

    logger.info("Запуск бота...")

    try:
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    finally:
        logger.info("Бот остановлен, выполняю cleanup...")
        from services.vibe import list_active_pty, kill_pty
        for sess in list_active_pty():
            kill_pty(sess.user_id)
        if REDIS_ENABLED:
            from services.redis_storage import close_redis
            await close_redis()
        await dispose_db()
        logger.info("Cleanup завершён")


if __name__ == "__main__":
    asyncio.run(main())
