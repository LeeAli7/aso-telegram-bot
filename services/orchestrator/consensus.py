"""Consensus-режим: сбор ответов + формирование единого ответа."""
import asyncio
from services.orchestrator.base import BaseOrchestrator, OrchestratorResult
from services.providers.base import BaseAIProvider, ProviderConfig
from services.providers.openai_compat import OpenAICompatibleProvider


class ConsensusOrchestrator(BaseOrchestrator):
    def __init__(self, providers: list[BaseAIProvider], synthesizer: BaseAIProvider = None):
        self.providers = providers
        self.synthesizer = synthesizer

    async def execute(self, messages: list[dict]) -> OrchestratorResult:
        tasks = [p.generate(messages) for p in self.providers]
        responses = await asyncio.gather(*tasks, return_exceptions=True)

        result = OrchestratorResult()
        for resp in responses:
            if isinstance(resp, Exception):
                continue
            result.responses.append(resp)

        if self.synthesizer and result.responses:
            consensus_prompt = self._build_consensus_prompt(messages, result.responses)
            consensus = await self.synthesizer.generate(consensus_prompt)
            result.consensus = consensus.content

        return result

    def _build_consensus_prompt(self, original_messages: list[dict], responses: list) -> list[dict]:
        last_user_msg = ""
        for m in reversed(original_messages):
            if m.get("role") == "user":
                last_user_msg = m["content"]
                break

        parts = [f"# Вопрос пользователя:\n{last_user_msg}\n"]
        for i, r in enumerate(responses):
            parts.append(f"## Ответ {i + 1} ({r.provider_name}):\n{r.content}\n")

        parts.append("\n# Задача: Сформируй единый, точный и полный ответ на основе всех ответов выше.")
        return [{"role": "user", "content": "\n".join(parts)}]
