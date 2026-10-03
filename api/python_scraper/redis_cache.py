import json
import logging
import os
from typing import Any, Optional
import redis

logger = logging.getLogger(__name__)

class RedisCache:
    def __init__(self, host: str = "localhost", port: int = 6379, db: int = 0):
        self.host = os.getenv("REDIS_HOST", host)
        self.port = int(os.getenv("REDIS_PORT", port))
        self.db = int(os.getenv("REDIS_DB", db))
        self.password = os.getenv("REDIS_PASSWORD", None)
        self.prefix = "sakura:"
        self.client: Optional[redis.Redis] = None
        self.enabled = False
        self._connect()

    def _connect(self):
        try:
            self.client = redis.Redis(
                host=self.host,
                port=self.port,
                db=self.db,
                password=self.password,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=3
            )
            self.client.ping()
            self.enabled = True
            logger.info("Successfully connected to Redis cache.")
        except Exception as e:
            logger.warning(f"Redis cache unavailable, running without cache: {e}")
            self.enabled = False

    def get(self, key: str) -> Optional[Any]:
        if not self.enabled or not self.client:
            return None
        try:
            raw = self.client.get(f"{self.prefix}{key}")
            if raw is not None:
                return json.loads(raw)
        except Exception as e:
            logger.debug(f"Redis get error for {key}: {e}")
        return None

    def set(self, key: str, value: Any, ttl: int = 3600) -> bool:
        if not self.enabled or not self.client:
            return False
        try:
            serialized = json.dumps(value)
            self.client.set(f"{self.prefix}{key}", serialized, ex=ttl)
            return True
        except Exception as e:
            logger.debug(f"Redis set error for {key}: {e}")
            return False

    def delete(self, key: str) -> bool:
        if not self.enabled or not self.client:
            return False
        try:
            self.client.delete(f"{self.prefix}{key}")
            return True
        except Exception as e:
            logger.debug(f"Redis delete error for {key}: {e}")
            return False

# Global instance
cache = RedisCache()
