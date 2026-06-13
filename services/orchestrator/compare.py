"""Compare-режим: запрос к нескольким провайдерам, показ всех ответов."""
import asyncio
from services.orchestrator.base import BaseOrchestrator, OrchestratorResult
from services.providers.base import BaseAIProvider


class CompareOrchestrator(BaseOrchestrator):
    def __init__(self, providers: list[BaseAIProvider]):
        self.providers = providers

    async def execute(self, messages: list[dict]) -> OrchestratorResult:
        tasks = [p.generate(messages) for p in self.providers]
        responses = await asyncio.gather(*tasks, return_exceptions=True)

        result = OrchestratorResult()
        for i, resp in enumerate(responses):
            if isinstance(resp, Exception):
                result.responses.append(
                    type("ProviderResponse", (), {"content": f"⚠️ Ошибка: {resp}", "status": "error", "provider_name": self.providers[i].name})()
                )
            else:
                result.responses.append(resp)
        return result
