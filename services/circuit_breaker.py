"""
Circuit breaker для AI-провайдеров.
Если провайдер возвращает 3 ошибки подряд за 60 секунд — временно отключает его на 30 секунд.
Состояние блокировки сохраняется в JSON-файл, так что блокировка переживает рестарт бота.
"""

import time
import json
import os
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

FAIL_THRESHOLD = 3
FAIL_WINDOW = 60.0   # секунд — окно для подсчёта ошибок
COOLDOWN = 30.0       # секунд — время блокировки

STATE_FILE = os.path.join(os.path.dirname(__file__), "..", ".circuit_breaker_state.json")
# Нормализуем путь
STATE_FILE = os.path.normpath(STATE_FILE)


@dataclass
class CircuitState:
    failures: list[float] = field(default_factory=list)
    blocked_until: float = 0.0  # time.time() — может пережить рестарт

    @property
    def is_open(self) -> bool:
        return time.time() < self.blocked_until

    def record_failure(self):
        now = time.time()
        cutoff = now - FAIL_WINDOW
        self.failures = [t for t in self.failures if t > cutoff]
        self.failures.append(now)
        if len(self.failures) >= FAIL_THRESHOLD:
            self.blocked_until = now + COOLDOWN
            self.failures.clear()
            logger.warning("Circuit breaker OPEN for %ds (provider)", COOLDOWN)

    def record_success(self):
        self.failures.clear()


class CircuitBreaker:
    """Persistent circuit breaker keyed by provider ID."""

    def __init__(self):
        self._states: dict[int, CircuitState] = {}
        self._loaded = False

    def _ensure_loaded(self):
        if not self._loaded:
            self._load()
            self._loaded = True

    def _load(self):
        """Загружает blocked_until из файла (переживает рестарт бота)."""
        try:
            if not os.path.exists(STATE_FILE):
                return
            with open(STATE_FILE, "r") as f:
                data = json.load(f)
            now = time.time()
            for pid_str, blocked_until in data.items():
                pid = int(pid_str)
                if blocked_until > now:
                    # Провайдер всё ещё заблокирован — восстанавливаем состояние
                    self._states[pid] = CircuitState(blocked_until=blocked_until)
                    remaining = int(blocked_until - now)
                    logger.info(
                        "Circuit breaker restored for provider %d — blocked %ds remaining",
                        pid, remaining,
                    )
                else:
                    logger.info(
                        "Circuit breaker skipped expired block for provider %d", pid
                    )
        except Exception as e:
            logger.warning("Failed to load circuit breaker state: %s", e)

    def _save(self):
        """Сохраняет blocked_until всех открытых провайдеров в файл."""
        try:
            data = {}
            now = time.time()
            for pid, state in self._states.items():
                if state.blocked_until > now:
                    data[str(pid)] = state.blocked_until
            # Если никого нет — удаляем пустой файл
            if not data:
                if os.path.exists(STATE_FILE):
                    os.remove(STATE_FILE)
                return
            with open(STATE_FILE, "w") as f:
                json.dump(data, f)
        except Exception as e:
            logger.warning("Failed to save circuit breaker state: %s", e)

    def is_allowed(self, provider_id: int) -> bool:
        self._ensure_loaded()
        state = self._states.get(provider_id)
        if state is None:
            return True
        return not state.is_open

    def record_failure(self, provider_id: int):
        self._ensure_loaded()
        state = self._states.setdefault(provider_id, CircuitState())
        was_open = state.is_open
        state.record_failure()
        if state.is_open and not was_open:
            self._save()

    def record_success(self, provider_id: int):
        self._ensure_loaded()
        state = self._states.setdefault(provider_id, CircuitState())
        state.record_success()
        # Если был заблокирован — снимаем блокировку
        if state.blocked_until > 0:
            state.blocked_until = 0
            self._save()

    def blocked_message(self, provider_id: int) -> str | None:
        state = self._states.get(provider_id)
        if state is None:
            state = self._states.setdefault(provider_id, CircuitState())
        if state.is_open:
            remaining = int(state.blocked_until - time.time())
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
