"""Single-режим: запрос к одному провайдеру."""
from services.orchestrator.base import BaseOrchestrator, OrchestratorResult
from services.providers.base import BaseAIProvider


class SingleOrchestrator(BaseOrchestrator):
    def __init__(self, provider: BaseAIProvider):
        self.provider = provider

    async def execute(self, messages: list[dict]) -> OrchestratorResult:
        response = await self.provider.generate(messages)
        return OrchestratorResult(responses=[response])
