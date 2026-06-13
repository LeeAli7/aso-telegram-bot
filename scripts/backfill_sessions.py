"""Бэкфилд: создаёт дефолтные сессии для старых сообщений."""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.engine import AsyncSessionFactory, init_db
from database.models import ChatSession, Message
from sqlalchemy import select


async def backfill():
    await init_db()
    async with AsyncSessionFactory() as session:
        # Найти все сообщения без session_id
        result = await session.execute(
            select(Message).where(Message.session_id.is_(None))
            .order_by(Message.user_id, Message.provider_id, Message.id)
        )
        orphan_messages = result.scalars().all()

        if not orphan_messages:
            print("✅ Нет сообщений без сессии. Всё чисто.")
            return

        print(f"Найдено {len(orphan_messages)} сообщений без сессии.")

        # Группируем по (user_id, provider_id)
        groups = {}
        for msg in orphan_messages:
            key = (msg.user_id, msg.provider_id)
            if key not in groups:
                groups[key] = []
            groups[key].append(msg)

        for (uid, pid), msgs in groups.items():
            # Создаём сессию "Основной чат"
            chat_session = ChatSession(
                user_id=uid,
                provider_id=pid,
                name="Основной чат",
                is_active=True,
            )
            session.add(chat_session)
            await session.flush()

            # Привязываем сообщения
            for msg in msgs:
                msg.session_id = chat_session.id

            print(f"  user#{uid} / provider#{pid}: {len(msgs)} сообщений → сессия #{chat_session.id}")

        await session.commit()
        print("✅ Бэкфилд завершён.")


if __name__ == "__main__":
    asyncio.run(backfill())
