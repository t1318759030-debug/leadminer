"""
Redis 缓存层
工业级分布式缓存，支持连接池、序列化、TTL、命名空间
"""
import json
import hashlib
import time
from typing import Any, Optional
from loguru import logger


class RedisCache:
    """Redis 缓存客户端（优雅降级：Redis 不可用时回退到内存缓存）"""

    def __init__(self, redis_url: str = "redis://localhost:6379/0", prefix: str = "leadminer"):
        self._prefix = prefix
        self._redis = None
        self._fallback: dict[str, tuple[float, Any]] = {}
        self._available = False
        try:
            import redis.asyncio as aioredis
            self._redis = aioredis.from_url(
                redis_url,
                encoding="utf-8",
                decode_responses=True,
                max_connections=20,
                socket_connect_timeout=5,
                socket_timeout=5,
                retry_on_timeout=True,
            )
            self._available = True
            logger.info(f"Redis 缓存已连接: {redis_url}")
        except Exception as e:
            logger.warning(f"Redis 不可用，回退到内存缓存: {e}")

    def _make_key(self, namespace: str, key: str) -> str:
        return f"{self._prefix}:{namespace}:{key}"

    async def get(self, namespace: str, key: str) -> Optional[Any]:
        full_key = self._make_key(namespace, key)
        if self._available and self._redis:
            try:
                data = await self._redis.get(full_key)
                if data:
                    return json.loads(data)
                return None
            except Exception as e:
                logger.debug(f"Redis GET 失败: {e}")
                self._available = False
        # 回退到内存缓存
        if full_key in self._fallback:
            expires_at, value = self._fallback[full_key]
            if time.monotonic() > expires_at:
                del self._fallback[full_key]
                return None
            return value
        return None

    async def set(self, namespace: str, key: str, value: Any, ttl: int = 300) -> None:
        full_key = self._make_key(namespace, key)
        data = json.dumps(value, ensure_ascii=False, default=str)
        if self._available and self._redis:
            try:
                await self._redis.setex(full_key, ttl, data)
                return
            except Exception as e:
                logger.debug(f"Redis SET 失败: {e}")
                self._available = False
        self._fallback[full_key] = (time.monotonic() + ttl, value)

    async def delete(self, namespace: str, key: str) -> bool:
        full_key = self._make_key(namespace, key)
        if self._available and self._redis:
            try:
                result = await self._redis.delete(full_key)
                return result > 0
            except Exception:
                pass
        return self._fallback.pop(full_key, None) is not None

    async def clear_namespace(self, namespace: str) -> int:
        if self._available and self._redis:
            try:
                pattern = f"{self._prefix}:{namespace}:*"
                keys = []
                async for key in self._redis.scan_iter(match=pattern, count=100):
                    keys.append(key)
                if keys:
                    return await self._redis.delete(*keys)
                return 0
            except Exception:
                pass
        count = 0
        prefix = f"{self._prefix}:{namespace}:"
        for k in list(self._fallback.keys()):
            if k.startswith(prefix):
                del self._fallback[k]
                count += 1
        return count

    async def ping(self) -> bool:
        if self._available and self._redis:
            try:
                return await self._redis.ping()
            except Exception:
                return False
        return False

    async def close(self) -> None:
        if self._redis:
            try:
                await self._redis.close()
            except Exception:
                pass


# 全局 Redis 缓存实例
_cache: Optional[RedisCache] = None


def get_cache() -> RedisCache:
    global _cache
    if _cache is None:
        from app.config import settings
        redis_url = getattr(settings, "REDIS_URL", "redis://localhost:6379/0")
        _cache = RedisCache(redis_url=redis_url)
    return _cache
