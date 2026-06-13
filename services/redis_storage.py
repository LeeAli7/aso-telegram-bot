"""Redis storage backend — для FSM, кэша, rate limiting."""
from typing import Optional
from config import REDIS_URL, REDIS_ENABLED

_redis = None


async def get_redis():
    global _redis
    if not REDIS_ENABLED:
        return None
    if _redis is None:
        import redis.asyncio as aioredis
        _redis = aioredis.from_url(REDIS_URL, decode_responses=True)
    return _redis


async def close_redis():
    global _redis
    if _redis:
        await _redis.close()
        _redis = None


async def redis_set(key: str, value: str, ttl: int = 300) -> bool:
    r = await get_redis()
    if not r:
        return False
    await r.setex(key, ttl, value)
    return True


async def redis_get(key: str) -> Optional[str]:
    r = await get_redis()
    if not r:
        return None
    return await r.get(key)


async def redis_delete(key: str) -> bool:
    r = await get_redis()
    if not r:
        return False
    return bool(await r.delete(key))


async def redis_incr(key: str, ttl: int = 60) -> int:
    r = await get_redis()
    if not r:
        return 0
    val = await r.incr(key)
    if val == 1:
        await r.expire(key, ttl)
    return val
