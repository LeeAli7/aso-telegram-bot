"""Реестр провайдеров — фабрика и кэш."""
from typing import Optional
from database.models import Provider as ProviderModel
from services.providers.base import BaseAIProvider, ProviderConfig
from services.providers.openai_compat import OpenAICompatibleProvider


class ProviderRegistry:
    _providers: dict[int, BaseAIProvider] = {}

    def get(self, provider_model: ProviderModel) -> BaseAIProvider:
        pid = provider_model.id
        if pid in self._providers:
            return self._providers[pid]

        config = ProviderConfig(
            base_url=provider_model.base_url,
            api_key=provider_model.get_api_key() or "",
            model=provider_model.model,
            system_prompt=provider_model.system_prompt or "",
            temperature=provider_model.temperature,
            context_length=provider_model.context_length,
        )
        instance = OpenAICompatibleProvider(config)
        instance._provider_id = pid
        self._providers[pid] = instance
        return instance

    def invalidate(self, provider_id: int):
        self._providers.pop(provider_id, None)

    def clear(self):
        self._providers.clear()
