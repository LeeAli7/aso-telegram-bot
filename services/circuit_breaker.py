"""
Circuit breaker для AI-провайдеров.
Если провайдер возвращает 3 ошибки подряд за 60 секунд — временно отключает его на 30 секунд.
"""

import time
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

FAIL_THRESHOLD = 3
FAIL_WINDOW = 60.0   # секунд — окно для подсчёта ошибок
COOLDOWN = 30.0       # секунд — время блокировки


@dataclass
class CircuitState:
    failures: list[float] = field(default_factory=list)
    blocked_until: float = 0.0

    @property
    def is_open(self) -> bool:
        return time.monotonic() < self.blocked_until

    def record_failure(self):
        now = time.monotonic()
        cutoff = now - FAIL_WINDOW
        self.failures = [t for t in self.failures if t > cutoff]
        self.failures.append(now)
        if len(self.failures) >= FAIL_THRESHOLD:
            self.blocked_until = now + COOLDOWN
            self.failures.clear()
            logger.warning("Circuit breaker OPEN for %ds", COOLDOWN)

    def record_success(self):
        self.failures.clear()


class CircuitBreaker:
    """In-memory circuit breaker keyed by provider base URL."""

    def __init__(self):
        self._states: dict[int, CircuitState] = {}

    def is_allowed(self, provider_id: int) -> bool:
        state = self._states.get(provider_id)
        if state is None:
            return True
        return not state.is_open

    def record_failure(self, provider_id: int):
        state = self._states.setdefault(provider_id, CircuitState())
        state.record_failure()

    def record_success(self, provider_id: int):
        state = self._states.setdefault(provider_id, CircuitState())
        state.record_success()

    def blocked_message(self, provider_id: int) -> str | None:
        state = self._states.get(provider_id)
        if state and state.is_open:
            remaining = int(state.blocked_until - time.monotonic())
            return (
                f"⚠️ Провайдер временно недоступен "
                f"(слишком много ошибок).\n"
                f"Попробуй через {max(1, remaining)} сек."
            )
        return None


_circuit_breaker: CircuitBreaker | None = None


def get_circuit_breaker() -> CircuitBreaker:
    global _circuit_breaker
    if _circuit_breaker is None:
        _circuit_breaker = CircuitBreaker()
    return _circuit_breaker
