"""Response caching layer for flight API requests."""

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    """A cached API response."""

    data: dict[str, Any]
    cached_at: datetime
    hits: int = 0

    def is_expired(self, ttl_seconds: int) -> bool:
        """Check if this entry has expired.

        Args:
            ttl_seconds: Time-to-live in seconds.

        Returns:
            True if expired, False otherwise.
        """
        age = (datetime.now(timezone.utc) - self.cached_at).total_seconds()
        return age > ttl_seconds


class FlightCache:
    """In-memory cache for flight API responses.

    Caches responses based on request parameters to minimize API calls.
    SerpApi cached searches are free, so this helps stay within free tier.
    """

    def __init__(self, default_ttl_seconds: int = 3600) -> None:
        """Initialize the cache.

        Args:
            default_ttl_seconds: Default time-to-live for cache entries (1 hour).
        """
        self._cache: dict[str, CacheEntry] = {}
        self._default_ttl = default_ttl_seconds
        self._max_size = 1000

    def _make_key(self, params: dict[str, Any]) -> str:
        """Create a cache key from request parameters.

        Args:
            params: Request parameters.

        Returns:
            A hash-based cache key.
        """
        # Normalize parameters for consistent keys
        normalized = {k: str(v) for k, v in sorted(params.items())}
        key_str = json.dumps(normalized, sort_keys=True)
        return hashlib.md5(key_str.encode()).hexdigest()

    def get(self, params: dict[str, Any]) -> dict[str, Any] | None:
        """Get a cached response.

        Args:
            params: Request parameters.

        Returns:
            Cached data if found and not expired, None otherwise.
        """
        key = self._make_key(params)

        if entry := self._cache.get(key):
            if entry.is_expired(self._default_ttl):
                # Remove expired entry
                del self._cache[key]
                logger.debug(f"Cache expired for key: {key[:8]}...")
                return None

            entry.hits += 1
            logger.debug(f"Cache hit for key: {key[:8]}... (hits: {entry.hits})")
            return entry.data

        logger.debug(f"Cache miss for key: {key[:8]}...")
        return None

    def set(self, params: dict[str, Any], data: dict[str, Any]) -> None:
        """Cache a response.

        Args:
            params: Request parameters.
            data: Response data to cache.
        """
        # Evict oldest entry if cache is full
        if len(self._cache) >= self._max_size:
            oldest_key = min(
                self._cache.keys(),
                key=lambda k: self._cache[k].cached_at,
            )
            del self._cache[oldest_key]
            logger.debug(f"Cache full, evicted: {oldest_key[:8]}...")

        key = self._make_key(params)
        self._cache[key] = CacheEntry(
            data=data,
            cached_at=datetime.now(timezone.utc),
        )
        logger.debug(f"Cached response for key: {key[:8]}...")

    def clear(self) -> None:
        """Clear all cached entries."""
        self._cache.clear()
        logger.debug("Cache cleared")

    def cleanup_expired(self) -> int:
        """Remove all expired entries from the cache.

        Returns:
            Number of entries removed.
        """
        keys_to_remove = [
            k for k, v in self._cache.items()
            if v.is_expired(self._default_ttl)
        ]

        for key in keys_to_remove:
            del self._cache[key]

        if keys_to_remove:
            logger.debug(f"Cleaned up {len(keys_to_remove)} expired cache entries")

        return len(keys_to_remove)

    @property
    def size(self) -> int:
        """Current cache size."""
        return len(self._cache)

    @property
    def stats(self) -> dict[str, Any]:
        """Get cache statistics.

        Returns:
            Dictionary with cache stats.
        """
        total_hits = sum(e.hits for e in self._cache.values())
        return {
            "size": len(self._cache),
            "max_size": self._max_size,
            "ttl_seconds": self._default_ttl,
            "total_hits": total_hits,
        }


# Global cache instance
_global_cache: FlightCache | None = None


def get_cache(ttl_seconds: int = 3600) -> FlightCache:
    """Get the global cache instance.

    Args:
        ttl_seconds: Time-to-live for cache entries.

    Returns:
        The global FlightCache instance.
    """
    global _global_cache

    if _global_cache is None:
        _global_cache = FlightCache(default_ttl_seconds=ttl_seconds)

    return _global_cache
