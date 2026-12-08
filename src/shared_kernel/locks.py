from contextlib import contextmanager
from typing import Generator, Optional
import uuid
import redis
from django.conf import settings


class DistributedLockAcquisitionError(RuntimeError):
    """Raised when a Redis distributed lock cannot be acquired."""


# Atomic Lua script: release lock ONLY if the stored token matches our unique caller token
UNLOCK_LUA_SCRIPT = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
else
    return 0
end
"""



def get_redis_client() -> redis.Redis:
    return redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)



class RedisDistributedLock:
    """
    Production-grade Redis Distributed Lock using atomic SET NX EX for acquisition
    and a Lua compare-and-delete script for safe release.
    """

    def __init__(
        self,
        lock_key: str,
        ttl_seconds: int = 30,
        redis_client: Optional[redis.Redis] = None,
    ) -> None:
        self.lock_key = f'aegis:lock:{lock_key}'
        self.ttl_seconds = ttl_seconds
        self.redis_client = redis_client or get_redis_client()
        self.token = str(uuid.uuid4())
        self._acquired = False

    def acquire(self) -> bool:
        result = self.redis_client.set(
            name=self.lock_key,
            value=self.token,
            nx=True,
            ex=self.ttl_seconds,
        )
        self._acquired = bool(result)
        return self._acquired

    def release(self) -> bool:
        if not self._acquired:
            return False
        try:
            released = self.redis_client.eval(
                UNLOCK_LUA_SCRIPT,
                1,
                self.lock_key,
                self.token,
            )
            return bool(released)
        finally:
            self._acquired = False



@contextmanager
def distributed_lock(
    lock_key: str,
    ttl_seconds: int = 30,
    redis_client: Optional[redis.Redis] = None,
) -> Generator[RedisDistributedLock, None, None]:
    lock = RedisDistributedLock(
        lock_key=lock_key,
        ttl_seconds=ttl_seconds,
        redis_client=redis_client,
    )
    if not lock.acquire():
        raise DistributedLockAcquisitionError(
            f'Resource is currently locked by another in-flight operation: {lock_key}'
        )
    try:
        yield lock
    finally:
        lock.release()


