#!/usr/bin/env python3
"""
Скрипт миграции базы данных для новых функций
"""

import asyncio
import logging
import sys
import os

# Добавляем путь к корневой директории ДО импортов проекта
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from database.session import async_session
from database.models import Base

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def migrate_database():
    """Выполняет миграцию базы данных"""
    
    logger.info("Starting database migration...")
    
    async with async_session() as session:
        try:
            # Вспомогательная: пробует выполнить ALTER, игнорирует дубликат колонки
            async def _safe_alter(sql: str, label: str):
                try:
                    await session.execute(text(sql))
                    logger.info(f"  OK: {label}")
                except Exception as e:
                    err_msg = str(e).lower()
                    if "already exists" in err_msg or "duplicate column" in err_msg:
                        logger.info(f"  SKIP (already exists): {label}")
                    else:
                        logger.error(f"  FAIL: {label} — {e}")
                        raise

            # 1. Добавляем поле для chat_type в таблицу messages
            logger.info("Adding chat_type column to messages table...")
            await _safe_alter(
                "ALTER TABLE messages ADD COLUMN chat_type TEXT DEFAULT 'dm'",
                "messages.chat_type"
            )
            
            # 2. Добавляем поле chat_id для групповых чатов
            logger.info("Adding chat_id column to messages table...")
            await _safe_alter(
                "ALTER TABLE messages ADD COLUMN chat_id BIGINT",
                "messages.chat_id"
            )
            
            # 3. Добавляем поле для api_key_encrypted в таблицу providers
            logger.info("Adding api_key_encrypted column to providers table...")
            await _safe_alter(
                "ALTER TABLE providers ADD COLUMN api_key_encrypted TEXT",
                "providers.api_key_encrypted"
            )
            
            # 4. Индексы
            logger.info("Creating indexes...")
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_messages_user_provider_chat 
                ON messages (user_id, provider_id, chat_type)
            """))
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_messages_chat_id 
                ON messages (chat_id)
            """))

            # 6. group_settings: добавляем owner_telegram_id
            logger.info("Adding owner_telegram_id column to group_settings...")
            await _safe_alter(
                "ALTER TABLE group_settings ADD COLUMN owner_telegram_id BIGINT",
                "group_settings.owner_telegram_id"
            )
            # Заполняем из users таблицы
            logger.info("Populating owner_telegram_id from users...")
            try:
                await session.execute(text("""
                    UPDATE group_settings SET owner_telegram_id = (
                        SELECT users.telegram_id FROM users WHERE users.id = group_settings.owner_id
                    ) WHERE owner_telegram_id IS NULL
                """))
                logger.info("  OK: populated owner_telegram_id")
            except Exception:
                pass

            # 7. Убираем уникальность с group_id
            logger.info("Removing unique constraint on group_settings.group_id...")
            try:
                await session.execute(text("DROP INDEX IF EXISTS sqlite_autoindex_group_settings_1"))
            except Exception:
                pass

            # 8. Составной уникальный индекс
            logger.info("Creating composite unique index on (group_id, owner_id)...")
            await session.execute(text("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_group_settings_group_owner
                ON group_settings (group_id, owner_id)
            """))

            # 9. Таблица bot_responses
            logger.info("Creating bot_responses table...")
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS bot_responses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id BIGINT NOT NULL,
                    message_id BIGINT NOT NULL,
                    user_id INTEGER NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                )
            """))
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_bot_responses_lookup
                ON bot_responses (chat_id, message_id)
            """))
            
            # 10. Поле show_reasoning для пользователей
            logger.info("Adding show_reasoning column to users table...")
            await _safe_alter(
                "ALTER TABLE users ADD COLUMN show_reasoning BOOLEAN DEFAULT TRUE",
                "users.show_reasoning"
            )

            # 11. Поле safe_thinking для пользователей
            logger.info("Adding safe_thinking column to users table...")
            await _safe_alter(
                "ALTER TABLE users ADD COLUMN safe_thinking BOOLEAN DEFAULT FALSE",
                "users.safe_thinking"
            )

            await session.commit()
            logger.info("Migration completed successfully!")
            
        except Exception as e:
            logger.error(f"Migration failed: {e}")
            await session.rollback()
            raise


if __name__ == "__main__":
    asyncio.run(migrate_database())