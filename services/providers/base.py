"""Базовый класс для AI провайдеров."""
import abc
import logging
from dataclasses import dataclass
from typing import Optional, AsyncIterator
from services.translations import tr

logger = logging.getLogger(__name__)
@dataclass
class ProviderConfig:
    base_url: str
    api_key: str
    model: str
    system_prompt: str = ""
    temperature: float = 0.7
    context_length: int = 20
    max_tokens: int = 4096


@dataclass
class ProviderResponse:
    content: str
    reasoning: str = ""
    model: str = ""
    provider_name: str = ""
    latency: float = 0.0
    tokens_input: int = 0
    tokens_output: int = 0
    status: str = "success"

    def is_error(self) -> bool:
        return self.status != "success"


class BaseAIProvider(abc.ABC):
    name: str = "base"

    def __init__(self, config: ProviderConfig):
        self.config = config

    @abc.abstractmethod
    async def generate(self, messages: list[dict], user_id: int = 0, lang: str = "ru") -> ProviderResponse:
        ...

    @abc.abstractmethod
    async def stream(self, messages: list[dict], user_id: int = 0, lang: str = "ru") -> AsyncIterator[tuple[str, str]]:
        ...

    async def list_models(self) -> list[str]:
        return [self.config.model]

    def validate(self, lang: str = "ru") -> Optional[str]:
        """Проверяет конфигурацию. Возвращает None если всё ок, иначе строку ошибки."""
        if not self.config.base_url:
            return tr(lang, "provider_err_no_base_url")
        if not self.config.api_key:
            return tr(lang, "provider_err_no_api_key")
        if not self.config.model:
            return tr(lang, "provider_err_no_model")
        return None
