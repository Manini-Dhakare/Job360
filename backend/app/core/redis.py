"""
Redis Connection & Caching Layer Setup
Provides async Redis client with automatic in-memory LRU+TTL fallback when Redis is unavailable.
"""
from collections import OrderedDict
import json
import time
from typing import Any, Optional

import redis.asyncio as aioredis
from app.core.config import settings

redis_client: aioredis.Redis = aioredis.from_url(
    settings.REDIS_URL,
    encoding="utf-8",
    decode_responses=True,
    socket_connect_timeout=0.5,
    socket_timeout=0.5,
)

_LOCAL_CACHE_MAX = 2048
_local_cache: "OrderedDict[str, tuple[float, str]]" = OrderedDict()


async def get_redis():
    """Dependency for obtaining async Redis client."""
    return redis_client


def _local_get(key: str) -> Optional[str]:
    entry = _local_cache.get(key)
    if entry is None:
        return None
    expires_at, raw = entry
    if expires_at < time.monotonic():
        _local_cache.pop(key, None)
        return None
    _local_cache.move_to_end(key)
    return raw


def _local_set(key: str, raw: str, ttl_seconds: int) -> None:
    _local_cache[key] = (time.monotonic() + ttl_seconds, raw)
    _local_cache.move_to_end(key)
    while len(_local_cache) > _LOCAL_CACHE_MAX:
        _local_cache.popitem(last=False)


async def cache_get_json(key: str) -> Optional[Any]:
    """Fetch JSON-serialized value from Redis, falling back to local TTL cache."""
    try:
        raw = await redis_client.get(key)
        if raw is not None:
            return json.loads(raw)
    except Exception:
        pass
    raw_local = _local_get(key)
    if raw_local is not None:
        try:
            return json.loads(raw_local)
        except Exception:
            return None
    return None


async def cache_set_json(key: str, value: Any, ttl_seconds: int = 120) -> None:
    """Store JSON-serialized value in Redis (with TTL) and local fallback cache."""
    raw = json.dumps(value, default=str)
    _local_set(key, raw, ttl_seconds)
    try:
        await redis_client.set(key, raw, ex=ttl_seconds)
    except Exception:
        pass


async def cache_delete(key: str) -> None:
    """Delete a cache key from both local cache and Redis."""
    _local_cache.pop(key, None)
    try:
        await redis_client.delete(key)
    except Exception:
        pass


async def cache_delete_prefix(prefix: str) -> None:
    """Invalidate all local keys matching prefix (and best-effort Redis scan)."""
    for k in [k for k in _local_cache if k.startswith(prefix)]:
        _local_cache.pop(k, None)
    try:
        keys = [k async for k in redis_client.scan_iter(match=f"{prefix}*", count=200)]
        if keys:
            await redis_client.delete(*keys)
    except Exception:
        pass


_LOCAL_RATE_BUCKETS: "OrderedDict[str, list[float]]" = OrderedDict()
_LOCAL_RATE_MAX = 4096


async def check_rate_limit(key: str, max_attempts: int, window_seconds: int) -> bool:
    """Sliding/fixed-window rate limit check (Redis primary, bounded LRU memory fallback). Returns True if allowed."""
    redis_key = f"rl:{key}"
    try:
        count = await redis_client.incr(redis_key)
        if count == 1:
            await redis_client.expire(redis_key, window_seconds)
        return int(count) <= max_attempts
    except Exception:
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket = _LOCAL_RATE_BUCKETS.get(redis_key, [])
        bucket = [t for t in bucket if t > cutoff]
        allowed = len(bucket) < max_attempts
        if allowed:
            bucket.append(now)
        _LOCAL_RATE_BUCKETS[redis_key] = bucket
        _LOCAL_RATE_BUCKETS.move_to_end(redis_key)
        while len(_LOCAL_RATE_BUCKETS) > _LOCAL_RATE_MAX:
            _LOCAL_RATE_BUCKETS.popitem(last=False)
        return allowed
