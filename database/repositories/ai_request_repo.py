"""Репозиторий AI-запросов (логирование)."""
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, func
from database.repositories.base import BaseRepository
from database.models import AIRequest


class AIRequestRepository(BaseRepository[AIRequest]):
    def __init__(self, session):
        super().__init__(session, AIRequest)

    async def log(
        self,
        user_id: int,
        provider_id: int,
        model: str,
        tokens_input: int = 0,
        tokens_output: int = 0,
        latency: float = 0.0,
        status: str = "success",
        error_message: str = "",
    ) -> AIRequest:
        record = AIRequest(
            user_id=user_id,
            provider_id=provider_id,
            model=model,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            cost=self._estimate_cost(model, tokens_input, tokens_output),
            latency=latency,
            status=status,
            error_message=error_message,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    def _estimate_cost(self, model: str, inp: int, out: int) -> float:
        """Примерная стоимость в USD."""
        inp_cost = out_cost = 0.0
        ml = model.lower()
        if "gpt-4" in ml:
            inp_cost, out_cost = 10.0, 30.0
        elif "gpt-3.5" in ml:
            inp_cost, out_cost = 0.5, 1.5
        elif "claude-3" in ml:
            inp_cost, out_cost = 8.0, 24.0
        elif "gemini" in ml:
            inp_cost, out_cost = 0.5, 1.5
        elif "deepseek" in ml:
            inp_cost, out_cost = 0.14, 0.28
        else:
            inp_cost, out_cost = 1.0, 2.0
        return (inp * inp_cost + out * out_cost) / 1_000_000

    async def get_stats_today(self, user_id: int | None = None) -> dict:
        start = datetime.now(timezone.utc) - timedelta(hours=24)
        query = select(
            func.count(AIRequest.id),
            func.sum(AIRequest.tokens_input),
            func.sum(AIRequest.tokens_output),
            func.sum(AIRequest.cost),
            func.sum(AIRequest.latency),
        ).where(AIRequest.created_at >= start)
        if user_id:
            query = query.where(AIRequest.user_id == user_id)
        result = await self.session.execute(query)
        row = result.one()
        return {
            "total_requests": row[0] or 0,
            "total_tokens_in": row[1] or 0,
            "total_tokens_out": row[2] or 0,
            "total_cost": row[3] or 0.0,
            "total_latency": row[4] or 0.0,
        }

    async def count_errors_today(self, user_id: int | None = None) -> int:
        start = datetime.now(timezone.utc) - timedelta(hours=24)
        query = select(func.count(AIRequest.id)).where(
            AIRequest.created_at >= start,
            AIRequest.status == "error",
        )
        if user_id:
            query = query.where(AIRequest.user_id == user_id)
        result = await self.session.execute(query)
        return result.scalar() or 0
