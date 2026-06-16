"""Full bot startup test - step by step with flush"""
import sys
import asyncio
import logging

# Set up logging to see it
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("test")

print("=== STEP 1: basic imports ===", flush=True)
from config import BOT_TOKEN, get_encryption_key, ensure_workspaces_dir
from database.engine import init_db
from services.crypto import init_crypto

print("=== STEP 2: init ===", flush=True)
ensure_workspaces_dir()
init_crypto(get_encryption_key())
print("Crypto OK", flush=True)

print("=== STEP 3: cleanup ===", flush=True)
from services.vibe import cleanup_orphans
cleanup_orphans()
print("Cleanup OK", flush=True)

async def main():
    print("=== STEP 4: DB ===", flush=True)
    await init_db()
    print("DB OK", flush=True)

    print("=== STEP 5: aiogram ===", flush=True)
    from aiogram import Bot, Dispatcher
    from aiogram.fsm.storage.memory import MemoryStorage
    print("aiogram imports OK", flush=True)

    storage = MemoryStorage()
    bot = Bot(token=BOT_TOKEN)
    print("Bot created", flush=True)

    bot_info = await bot.get_me()
    print(f"Bot username: @{bot_info.username}", flush=True)

    dp = Dispatcher(storage=storage)
    dp.workflow_data["bot_username"] = f"@{bot_info.username}"

    from middlewares.db import DbSessionMiddleware
    dp.message.middleware(DbSessionMiddleware())
    dp.callback_query.middleware(DbSessionMiddleware())

    print("=== STEP 6: routers ===", flush=True)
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
    print("All routers imported", flush=True)

    dp.include_router(common_router)
    dp.include_router(providers_router)
    dp.include_router(vibe_router)
    dp.include_router(multimodal_router)
    dp.include_router(multimodal_settings_router)
    dp.include_router(models_router)
    dp.include_router(orchestrator_router)
    dp.include_router(chat_router)
    dp.include_router(sessions_router)
    dp.include_router(group_chat_router)
    dp.include_router(monitoring_router)

    print("=== STEP 7: polling ===", flush=True)
    await dp.start_polling(bot, allowed_updates=["message", "callback_query"])

if __name__ == "__main__":
    asyncio.run(main())
