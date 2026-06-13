"""Redis-backed implementations: rate limiter, cancel flags, session storage."""
import time
import logging

from config import REDIS_ENABLED
from services.redis_storage import get_redis

logger = logging.getLogger(__name__)


class RedisRateLimiter:
    """Sliding-window rate limiter backed by Redis."""

    def __init__(self, max_requests: int = 60, window_seconds: float = 60.0):
        self.max_requests = max_requests
        self.window = window_seconds
        self._prefix = "ratelimit:"

    async def check(self, key: str) -> bool:
        r = await get_redis()
        if not r:
            return True
        now = int(time.time())
        window_start = now - int(self.window)
        redis_key = f"{self._prefix}{key}"
        async with r.pipeline(transaction=True) as pipe:
            await pipe.zremrangebyscore(redis_key, 0, window_start)
            await pipe.zcard(redis_key)
            results = await pipe.execute()
        count = results[1]
        if count >= self.max_requests:
            return False
        await r.zadd(redis_key, {str(now): now})
        await r.expire(redis_key, int(self.window * 2))
        return True

    async def remaining(self, key: str) -> int:
        r = await get_redis()
        if not r:
            return self.max_requests
        now = int(time.time())
        window_start = now - int(self.window)
        redis_key = f"{self._prefix}{key}"
        await r.zremrangebyscore(redis_key, 0, window_start)
        count = await r.zcard(redis_key)
        return max(0, self.max_requests - count)


class RedisCancelFlags:
    """Cancel flags backed by Redis with memory fallback."""

    def __init__(self):
        self._prefix = "cancel:"
        self._memory: dict[int, bool] = {}

    async def set(self, user_id: int):
        r = await get_redis()
        if not r:
            self._memory[user_id] = True
            return
        await r.setex(f"{self._prefix}{user_id}", 300, "1")

    async def is_set(self, user_id: int) -> bool:
        r = await get_redis()
        if not r:
            return user_id in self._memory
        return bool(await r.get(f"{self._prefix}{user_id}"))

    async def clear(self, user_id: int):
        r = await get_redis()
        if not r:
            self._memory.pop(user_id, None)
            return
        await r.delete(f"{self._prefix}{user_id}")

    async def check_and_clear(self, user_id: int) -> bool:
        """Atomically checks if flag is set and clears it. Returns True if was set."""
        r = await get_redis()
        if not r:
            was_set = user_id in self._memory
            self._memory.pop(user_id, None)
            return was_set
        result = await r.getdel(f"{self._prefix}{user_id}")
        return result is not None

    async def set_with_ts(self, user_id: int):
        """Sets flag (compatible with old timestamp-based API)."""
        await self.set(user_id)


def get_rate_limiter():
    """Factory that returns the appropriate rate limiter."""
    if REDIS_ENABLED:
        try:
            return RedisRateLimiter()
        except Exception:
            logger.warning("Redis rate limiter unavailable, falling back to memory")
    from utils.rate_limiter import get_rate_limiter as get_memory_limiter
    return get_memory_limiter()
