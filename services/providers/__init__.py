"""Provider Layer — абстракция над AI провайдерами."""
from services.providers.base import BaseAIProvider, ProviderConfig, ProviderResponse
from services.providers.openai_compat import OpenAICompatibleProvider
from services.providers.registry import ProviderRegistry

registry = ProviderRegistry()

__all__ = [
    "BaseAIProvider",
    "ProviderConfig",
    "ProviderResponse",
    "OpenAICompatibleProvider",
    "ProviderRegistry",
    "registry",
]
