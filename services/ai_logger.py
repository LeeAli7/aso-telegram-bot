"""Логирование AI-запросов в таблицу ai_requests."""
import time
import logging
from typing import Optional, AsyncIterator
from database.repositories.ai_request_repo import AIRequestRepository
from database.session import async_session

logger = logging.getLogger(__name__)


async def log_ai_request(
    user_id: int,
    provider_id: int,
    model: str,
    tokens_input: int = 0,
    tokens_output: int = 0,
    latency: float = 0.0,
    status: str = "success",
    error_message: str = "",
):
    try:
        async with async_session() as session:
            repo = AIRequestRepository(session)
            await repo.log(
                user_id=user_id,
                provider_id=provider_id,
                model=model,
                tokens_input=tokens_input,
                tokens_output=tokens_output,
                latency=latency,
                status=status,
                error_message=error_message,
            )
            await session.commit()
    except Exception as e:
        logger.warning("Failed to log AI request: %s", e)


class AIRequestLogger:
    """Контекстный менеджер для логирования AI-запросов."""

    def __init__(self, user_id: int, provider, model: str):
        self.user_id = user_id
        self.provider_id = provider.id if hasattr(provider, "id") else 0
        self.model = model
        self.start_time = 0.0
        self.status = "success"
        self.error_message = ""

    async def __aenter__(self):
        self.start_time = time.monotonic()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        latency = time.monotonic() - self.start_time
        if exc_type:
            self.status = "error"
            self.error_message = str(exc_val) if exc_val else str(exc_type.__name__)
        await log_ai_request(
            user_id=self.user_id,
            provider_id=self.provider_id,
            model=self.model,
            latency=latency,
            status=self.status,
            error_message=self.error_message,
        )
