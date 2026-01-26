"""Tests for flight API response cache."""

from datetime import datetime, timedelta, timezone

import pytest

from flight_tickets.api.cache import CacheEntry, FlightCache, get_cache


@pytest.fixture
def cache():
    """Create a fresh cache for each test."""
    # Clear global cache
    import flight_tickets.api.cache as cache_module
    cache_module._global_cache = None
    return FlightCache(default_ttl_seconds=3600)


class TestCacheEntry:
    """Test CacheEntry functionality."""

    def test_is_expired_false(self):
        """Test entry that is not expired."""
        entry = CacheEntry(
            data={"test": "data"},
            cached_at=datetime.now(timezone.utc),
        )
        assert entry.is_expired(3600) is False

    def test_is_expired_true(self):
        """Test entry that is expired."""
        entry = CacheEntry(
            data={"test": "data"},
            cached_at=datetime.now(timezone.utc) - timedelta(seconds=3700),
        )
        assert entry.is_expired(3600) is True

    def test_hit_counter(self):
        """Test hit counter increments."""
        entry = CacheEntry(
            data={"test": "data"},
            cached_at=datetime.now(timezone.utc),
            hits=0,
        )
        assert entry.hits == 0
        entry.hits += 1
        assert entry.hits == 1


class TestFlightCache:
    """Test FlightCache functionality."""

    def test_make_key_consistent(self, cache):
        """Test cache key is consistent for same params."""
        params1 = {"origin": "MSP", "dest": "JFK", "date": "2025-02-24"}
        params2 = {"dest": "JFK", "origin": "MSP", "date": "2025-02-24"}
        params3 = {"origin": "MSP", "dest": "LAX", "date": "2025-02-24"}

        key1 = cache._make_key(params1)
        key2 = cache._make_key(params2)
        key3 = cache._make_key(params3)

        # Same params in different order should produce same key
        assert key1 == key2
        # Different params should produce different key
        assert key1 != key3

    def test_cache_miss(self, cache):
        """Test cache miss returns None."""
        result = cache.get({"origin": "MSP", "dest": "JFK"})
        assert result is None

    def test_cache_hit(self, cache):
        """Test cache hit returns data."""
        params = {"origin": "MSP", "dest": "JFK"}
        data = {"flights": [{"price": 15600}]}

        cache.set(params, data)
        result = cache.get(params)

        assert result == data

    def test_cache_expiration(self, cache):
        """Test expired entries are removed on get."""
        params = {"origin": "MSP", "dest": "JFK"}
        data = {"flights": [{"price": 15600}]}

        # Create cache with short TTL
        short_cache = FlightCache(default_ttl_seconds=1)
        short_cache.set(params, data)

        # Should hit immediately
        assert short_cache.get(params) == data

        # Wait for expiration
        import time
        time.sleep(2)

        # Should miss after expiration
        assert short_cache.get(params) is None

    def test_cache_max_size_eviction(self, cache):
        """Test oldest entry is evicted when cache is full."""
        small_cache = FlightCache(default_ttl_seconds=3600)
        small_cache._max_size = 3

        params1 = {"q": "1"}
        params2 = {"q": "2"}
        params3 = {"q": "3"}
        params4 = {"q": "4"}

        small_cache.set(params1, {"data": "1"})
        small_cache.set(params2, {"data": "2"})
        small_cache.set(params3, {"data": "3"})

        assert small_cache.size == 3

        # Adding 4th item should evict the oldest
        small_cache.set(params4, {"data": "4"})

        assert small_cache.size == 3
        assert small_cache.get(params1) is None  # Evicted
        assert small_cache.get(params2) == {"data": "2"}
        assert small_cache.get(params4) == {"data": "4"}

    def test_clear(self, cache):
        """Test clearing the cache."""
        cache.set({"q": "1"}, {"data": "1"})
        cache.set({"q": "2"}, {"data": "2"})

        assert cache.size == 2

        cache.clear()

        assert cache.size == 0

    def test_cleanup_expired(self, cache):
        """Test cleanup removes expired entries."""
        cache = FlightCache(default_ttl_seconds=1)

        cache.set({"q": "1"}, {"data": "1"})
        cache.set({"q": "2"}, {"data": "2"})

        import time
        time.sleep(2)

        removed = cache.cleanup_expired()
        assert removed == 2
        assert cache.size == 0

    def test_stats(self, cache):
        """Test cache statistics."""
        cache.set({"q": "1"}, {"data": "1"})
        cache.get({"q": "1"})
        cache.get({"q": "1"})

        stats = cache.stats
        assert stats["size"] == 1
        assert stats["max_size"] == 1000
        assert stats["ttl_seconds"] == 3600
        assert stats["total_hits"] == 2

    def test_global_cache(self):
        """Test global cache singleton."""
        import flight_tickets.api.cache as cache_module

        # Reset global cache
        cache_module._global_cache = None

        cache1 = get_cache()
        cache2 = get_cache()

        # Should return same instance
        assert cache1 is cache2


class TestCacheIntegration:
    """Integration tests for cache with API client."""

    def test_cache_key_includes_api_key(self, cache):
        """Test cache key includes all params including api_key."""
        params_with_key = {
            "api_key": "secret123",
            "origin": "MSP",
            "dest": "JFK",
        }
        params_with_different_key = {
            "api_key": "different456",
            "origin": "MSP",
            "dest": "JFK",
        }

        key1 = cache._make_key(params_with_key)
        key2 = cache._make_key(params_with_different_key)

        # Keys should be different because api_key is different
        assert key1 != key2

    def test_api_client_filters_api_key_before_caching(self, cache):
        """Test that API client filters out api_key before storing in cache."""
        # Simulate what SerpApiClient does
        params_with_api_key = {
            "api_key": "secret123",
            "engine": "google_flights",
            "origin": "MSP",
            "dest": "JFK",
        }

        # Client filters api_key before caching
        cache_params = {k: v for k, v in params_with_api_key.items() if k != "api_key"}
        cache.set(cache_params, {"data": "test"})

        # Should be able to retrieve with params that have different api_key
        # but same other params
        params_with_different_key = {
            "api_key": "different456",
            "engine": "google_flights",
            "origin": "MSP",
            "dest": "JFK",
        }
        cache_params2 = {k: v for k, v in params_with_different_key.items() if k != "api_key"}

        result = cache.get(cache_params2)
        assert result == {"data": "test"}
