import time
import asyncio
from collections import defaultdict, deque


class RateLimiter:
    """Sliding-window rate limiter per API key (in-memory)."""

    def __init__(self, max_requests: int = 30, window_seconds: float = 60.0):
        self.max_requests = max_requests
        self.window = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(lambda: deque())
        self._lock = asyncio.Lock()

    @property
    def limit(self) -> int:
        return self.max_requests

    async def remaining(self, key: str) -> int:
        """Количество оставшихся запросов в текущем окне."""
        now = time.monotonic()
        async with self._lock:
            await self._clean(key, now)
            return max(0, self.max_requests - len(self._buckets[key]))

    async def retry_after(self, key: str) -> int:
        """Секунды до сброса окна (для заголовка Retry-After)."""
        now = time.monotonic()
        async with self._lock:
            await self._clean(key, now)
            if self._buckets[key]:
                reset_at = int(self._buckets[key][0] + self.window)
                return max(1, reset_at - int(now))
            return 1

    async def _clean(self, key: str, now: float):
        cutoff = now - self.window
        bucket = self._buckets[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

    async def check(self, key: str) -> bool:
        now = time.monotonic()
        async with self._lock:
            await self._clean(key, now)
            if len(self._buckets[key]) >= self.max_requests:
                return False
            self._buckets[key].append(now)
            return True

    async def info(self, key: str) -> dict:
        """Возвращает информацию о состоянии лимитов для заголовков."""
        now = time.monotonic()
        async with self._lock:
            await self._clean(key, now)
            remaining = max(0, self.max_requests - len(self._buckets[key]))
            reset_at = int(self._buckets[key][0] + self.window) if self._buckets[key] else int(now + self.window)
            return {
                "X-RateLimit-Limit": str(self.max_requests),
                "X-RateLimit-Remaining": str(remaining),
                "X-RateLimit-Reset": str(reset_at),
            }


_rate_limiter: RateLimiter | None = None


def get_rate_limiter() -> RateLimiter:
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter
