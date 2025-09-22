"""
Redis cache manager for Google Lens data.

This module provides caching functionality for scraped data,
including TTL management, serialization, and cache invalidation.
"""

import json
import pickle
import hashlib
import time
from typing import Any, Optional, Dict, List, Union, TypeVar, Generic
from pathlib import Path
from functools import wraps

import redis
from redis.exceptions import RedisError, ConnectionError, TimeoutError

from ..config.settings import RedisSettings, CacheSettings
from ..models.scraped_data import ScrapedData
from ..utils.logging import get_logger

T = TypeVar('T')


class CacheManager:
    """
    Redis cache manager for Google Lens data.

    Provides methods for caching and retrieving scraped data,
    with support for TTL, serialization, and cache invalidation.
    """

    def __init__(self, redis_settings: Optional[RedisSettings] = None, cache_settings: Optional[CacheSettings] = None):
        """
        Initialize the cache manager.

        Args:
            redis_settings: Redis connection settings
            cache_settings: Cache configuration settings
        """
        self.redis_settings = redis_settings or RedisSettings()
        self.cache_settings = cache_settings or CacheSettings()
        self.logger = get_logger(__name__)
        self._redis_client: Optional[redis.Redis] = None
        self._is_connected = False

    def connect(self) -> bool:
        """
        Connect to Redis server.

        Returns:
            True if connection successful, False otherwise
        """
        try:
            self.logger.info("Connecting to Redis cache")

            self._redis_client = redis.Redis(
                host=self.redis_settings.host,
                port=self.redis_settings.port,
                password=self.redis_settings.password,
                db=self.redis_settings.db,
                decode_responses=False,  # Keep as bytes for pickle
                socket_timeout=self.redis_settings.timeout,
                socket_connect_timeout=self.redis_settings.timeout,
                retry_on_timeout=True,
                health_check_interval=30
            )

            # Test connection
            self._redis_client.ping()
            self._is_connected = True
            self.logger.info("Successfully connected to Redis cache")
            return True

        except (ConnectionError, TimeoutError, RedisError) as e:
            self.logger.error(f"Failed to connect to Redis: {e}")
            self._is_connected = False
            return False

    def disconnect(self) -> None:
        """Disconnect from Redis server."""
        if self._redis_client:
            try:
                self._redis_client.close()
                self.logger.info("Disconnected from Redis cache")
            except Exception as e:
                self.logger.warning(f"Error disconnecting from Redis: {e}")
            finally:
                self._redis_client = None
                self._is_connected = False

    def is_connected(self) -> bool:
        """Check if connected to Redis."""
        if not self._is_connected or not self._redis_client:
            return False
        try:
            self._redis_client.ping()
            return True
        except:
            self._is_connected = False
            return False

    def _generate_key(self, prefix: str, identifier: str) -> str:
        """
        Generate a cache key.

        Args:
            prefix: Key prefix
            identifier: Unique identifier

        Returns:
            Cache key string
        """
        # Create a hash of the identifier to ensure valid Redis key
        hash_obj = hashlib.md5(identifier.encode())
        return f"{prefix}:{hash_obj.hexdigest()}"

    def _serialize_data(self, data: Any) -> bytes:
        """
        Serialize data for storage.

        Args:
            data: Data to serialize

        Returns:
            Serialized data as bytes
        """
        try:
            return pickle.dumps(data)
        except Exception as e:
            self.logger.error(f"Error serializing data: {e}")
            raise

    def _deserialize_data(self, data: bytes) -> Any:
        """
        Deserialize data from storage.

        Args:
            data: Serialized data

        Returns:
            Deserialized data
        """
        try:
            return pickle.loads(data)
        except Exception as e:
            self.logger.error(f"Error deserializing data: {e}")
            raise

    def set_scraped_data(
        self,
        image_path: Union[str, Path],
        scraped_data: ScrapedData,
        ttl: Optional[int] = None
    ) -> bool:
        """
        Cache scraped data for an image.

        Args:
            image_path: Path to the image
            scraped_data: Scraped data to cache
            ttl: Time to live in seconds (uses default if None)

        Returns:
            True if successful, False otherwise
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return False

        try:
            key = self._generate_key("scraped_data", str(image_path))
            serialized_data = self._serialize_data(scraped_data)

            ttl = ttl or self.cache_settings.default_ttl

            self._redis_client.setex(key, ttl, serialized_data)
            self.logger.debug(f"Cached scraped data for {image_path}")
            return True

        except Exception as e:
            self.logger.error(f"Error caching scraped data for {image_path}: {e}")
            return False

    def get_scraped_data(self, image_path: Union[str, Path]) -> Optional[ScrapedData]:
        """
        Retrieve cached scraped data for an image.

        Args:
            image_path: Path to the image

        Returns:
            ScrapedData object if found, None otherwise
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return None

        try:
            key = self._generate_key("scraped_data", str(image_path))
            data = self._redis_client.get(key)

            if data:
                scraped_data = self._deserialize_data(data)
                self.logger.debug(f"Retrieved cached data for {image_path}")
                return scraped_data
            else:
                self.logger.debug(f"No cached data found for {image_path}")
                return None

        except Exception as e:
            self.logger.error(f"Error retrieving cached data for {image_path}: {e}")
            return None

    def set_metadata(
        self,
        key: str,
        metadata: Dict[str, Any],
        ttl: Optional[int] = None
    ) -> bool:
        """
        Cache metadata.

        Args:
            key: Metadata key
            metadata: Metadata to cache
            ttl: Time to live in seconds

        Returns:
            True if successful, False otherwise
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return False

        try:
            cache_key = self._generate_key("metadata", key)
            serialized_data = json.dumps(metadata).encode('utf-8')

            ttl = ttl or self.cache_settings.default_ttl

            self._redis_client.setex(cache_key, ttl, serialized_data)
            self.logger.debug(f"Cached metadata for key: {key}")
            return True

        except Exception as e:
            self.logger.error(f"Error caching metadata for {key}: {e}")
            return False

    def get_metadata(self, key: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached metadata.

        Args:
            key: Metadata key

        Returns:
            Metadata dictionary if found, None otherwise
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return None

        try:
            cache_key = self._generate_key("metadata", key)
            data = self._redis_client.get(cache_key)

            if data:
                metadata = json.loads(data.decode('utf-8'))
                self.logger.debug(f"Retrieved cached metadata for key: {key}")
                return metadata
            else:
                self.logger.debug(f"No cached metadata found for key: {key}")
                return None

        except Exception as e:
            self.logger.error(f"Error retrieving cached metadata for {key}: {e}")
            return None

    def set_batch_result(
        self,
        batch_id: str,
        result: Dict[str, Any],
        ttl: Optional[int] = None
    ) -> bool:
        """
        Cache batch processing result.

        Args:
            batch_id: Unique batch identifier
            result: Batch result data
            ttl: Time to live in seconds

        Returns:
            True if successful, False otherwise
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return False

        try:
            key = self._generate_key("batch_result", batch_id)
            serialized_data = self._serialize_data(result)

            ttl = ttl or self.cache_settings.batch_ttl

            self._redis_client.setex(key, ttl, serialized_data)
            self.logger.debug(f"Cached batch result for {batch_id}")
            return True

        except Exception as e:
            self.logger.error(f"Error caching batch result for {batch_id}: {e}")
            return False

    def get_batch_result(self, batch_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached batch result.

        Args:
            batch_id: Unique batch identifier

        Returns:
            Batch result if found, None otherwise
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return None

        try:
            key = self._generate_key("batch_result", batch_id)
            data = self._redis_client.get(key)

            if data:
                result = self._deserialize_data(data)
                self.logger.debug(f"Retrieved cached batch result for {batch_id}")
                return result
            else:
                self.logger.debug(f"No cached batch result found for {batch_id}")
                return None

        except Exception as e:
            self.logger.error(f"Error retrieving cached batch result for {batch_id}: {e}")
            return None

    def delete_key(self, key: str) -> bool:
        """
        Delete a specific cache key.

        Args:
            key: Cache key to delete

        Returns:
            True if successful, False otherwise
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return False

        try:
            result = self._redis_client.delete(key)
            if result > 0:
                self.logger.debug(f"Deleted cache key: {key}")
                return True
            else:
                self.logger.debug(f"Cache key not found: {key}")
                return False

        except Exception as e:
            self.logger.error(f"Error deleting cache key {key}: {e}")
            return False

    def delete_pattern(self, pattern: str) -> int:
        """
        Delete all keys matching a pattern.

        Args:
            pattern: Redis key pattern (e.g., "scraped_data:*")

        Returns:
            Number of keys deleted
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return 0

        try:
            keys = self._redis_client.keys(pattern)
            if keys:
                deleted = self._redis_client.delete(*keys)
                self.logger.info(f"Deleted {deleted} keys matching pattern: {pattern}")
                return deleted
            else:
                self.logger.debug(f"No keys found matching pattern: {pattern}")
                return 0

        except Exception as e:
            self.logger.error(f"Error deleting keys matching pattern {pattern}: {e}")
            return 0

    def clear_all(self) -> int:
        """
        Clear all cached data.

        Returns:
            Number of keys deleted
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return 0

        try:
            keys = self._redis_client.keys("*")
            if keys:
                deleted = self._redis_client.delete(*keys)
                self.logger.info(f"Cleared all cache data: {deleted} keys deleted")
                return deleted
            else:
                self.logger.info("Cache is already empty")
                return 0

        except Exception as e:
            self.logger.error(f"Error clearing cache: {e}")
            return 0

    def get_cache_info(self) -> Dict[str, Any]:
        """
        Get cache statistics and information.

        Returns:
            Dictionary with cache information
        """
        if not self.is_connected():
            return {"connected": False}

        try:
            info = self._redis_client.info()
            keys = self._redis_client.keys("*")

            return {
                "connected": True,
                "total_keys": len(keys),
                "memory_usage": info.get("used_memory_human", "Unknown"),
                "redis_version": info.get("redis_version", "Unknown"),
                "uptime": info.get("uptime_in_seconds", 0),
                "connected_clients": info.get("connected_clients", 0),
                "total_commands_processed": info.get("total_commands_processed", 0),
                "keyspace_hits": info.get("keyspace_hits", 0),
                "keyspace_misses": info.get("keyspace_misses", 0)
            }

        except Exception as e:
            self.logger.error(f"Error getting cache info: {e}")
            return {"connected": False, "error": str(e)}

    def get_keys_by_pattern(self, pattern: str) -> List[str]:
        """
        Get all keys matching a pattern.

        Args:
            pattern: Redis key pattern

        Returns:
            List of matching keys
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return []

        try:
            keys = self._redis_client.keys(pattern)
            return [key.decode('utf-8') if isinstance(key, bytes) else key for key in keys]

        except Exception as e:
            self.logger.error(f"Error getting keys for pattern {pattern}: {e}")
            return []

    def set_ttl(self, key: str, ttl: int) -> bool:
        """
        Set TTL for a specific key.

        Args:
            key: Cache key
            ttl: Time to live in seconds

        Returns:
            True if successful, False otherwise
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return False

        try:
            result = self._redis_client.expire(key, ttl)
            if result:
                self.logger.debug(f"Set TTL for key {key}: {ttl}s")
            else:
                self.logger.debug(f"Key not found: {key}")
            return result

        except Exception as e:
            self.logger.error(f"Error setting TTL for key {key}: {e}")
            return False

    def get_ttl(self, key: str) -> Optional[int]:
        """
        Get TTL for a specific key.

        Args:
            key: Cache key

        Returns:
            TTL in seconds, -1 if no TTL, None if key doesn't exist
        """
        if not self.is_connected():
            self.logger.warning("Not connected to Redis")
            return None

        try:
            ttl = self._redis_client.ttl(key)
            if ttl == -2:
                self.logger.debug(f"Key not found: {key}")
                return None
            elif ttl == -1:
                self.logger.debug(f"Key {key} has no TTL")
                return -1
            else:
                self.logger.debug(f"Key {key} TTL: {ttl}s")
                return ttl

        except Exception as e:
            self.logger.error(f"Error getting TTL for key {key}: {e}")
            return None


def cache_result(ttl: Optional[int] = None, key_prefix: str = "function"):
    """
    Decorator to cache function results.

    Args:
        ttl: Time to live in seconds
        key_prefix: Prefix for cache keys

    Returns:
        Decorated function
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Import here to avoid circular imports
            from ..core.database import get_db

            # Get cache manager from database
            db = get_db()
            cache_manager = db.cache_manager

            if not cache_manager.is_connected():
                return func(*args, **kwargs)

            # Generate cache key
            key_parts = [key_prefix, func.__name__]
            key_parts.extend([str(arg) for arg in args])
            key_parts.extend([f"{k}:{v}" for k, v in sorted(kwargs.items())])
            cache_key = ":".join(key_parts)

            # Try to get from cache
            cached_result = cache_manager.get_metadata(cache_key)
            if cached_result is not None:
                return cached_result

            # Execute function and cache result
            result = func(*args, **kwargs)
            cache_manager.set_metadata(cache_key, result, ttl)

            return result
        return wrapper
    return decorator
