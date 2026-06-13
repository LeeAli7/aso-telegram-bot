"""Базовый класс оркестратора."""
import abc
from dataclasses import dataclass, field
from typing import Optional
from services.providers.base import ProviderResponse


@dataclass
class OrchestratorResult:
    responses: list[ProviderResponse] = field(default_factory=list)
    consensus: Optional[str] = None
    error: Optional[str] = None


class BaseOrchestrator(abc.ABC):
    @abc.abstractmethod
    async def execute(self, messages: list[dict]) -> OrchestratorResult:
        ...
