"""
Unit tests for performance optimization services.
"""

from datetime import datetime, timedelta

import pytest


class TestCacheEntry:
    """Tests for CacheEntry dataclass."""

    def test_entry_not_expired(self) -> None:
        """Test entry not expired."""
        from services.performance.cache import CacheEntry

        entry = CacheEntry(
            key="test",
            value="value",
            expires_at=datetime.utcnow() + timedelta(hours=1),
        )
        assert entry.is_expired is False

    def test_entry_expired(self) -> None:
        """Test entry expired."""
        from services.performance.cache import CacheEntry

        entry = CacheEntry(
            key="test",
            value="value",
            expires_at=datetime.utcnow() - timedelta(hours=1),
        )
        assert entry.is_expired is True

    def test_entry_no_expiration(self) -> None:
        """Test entry without expiration."""
        from services.performance.cache import CacheEntry

        entry = CacheEntry(
            key="test",
            value="value",
            expires_at=None,
        )
        assert entry.is_expired is False


class TestCacheStats:
    """Tests for CacheStats dataclass."""

    def test_hit_rate_calculation(self) -> None:
        """Test hit rate calculation."""
        from services.performance.cache import CacheStats

        stats = CacheStats(total_hits=75, total_misses=25)
        assert stats.hit_rate == 0.75

    def test_hit_rate_zero_requests(self) -> None:
        """Test hit rate with no requests."""
        from services.performance.cache import CacheStats

        stats = CacheStats()
        assert stats.hit_rate == 0.0


class TestCacheManager:
    """Tests for CacheManager."""

    @pytest.mark.asyncio
    async def test_manager_creation(self) -> None:
        """Test cache manager creation."""
        from services.performance.cache import CacheManager

        manager = CacheManager(
            max_entries=100,
            max_memory_mb=10.0,
            default_ttl_seconds=60,
        )
        assert manager.max_entries == 100

    @pytest.mark.asyncio
    async def test_set_and_get(self) -> None:
        """Test setting and getting values."""
        from services.performance.cache import CacheManager

        manager = CacheManager()
        await manager.set("key1", "value1")
        
        result = await manager.get("key1")
        assert result == "value1"

    @pytest.mark.asyncio
    async def test_get_missing_key(self) -> None:
        """Test getting non-existent key."""
        from services.performance.cache import CacheManager

        manager = CacheManager()
        result = await manager.get("nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_expired_entry_returns_none(self) -> None:
        """Test that expired entries return None."""
        from services.performance.cache import CacheManager, CacheEntry
        from datetime import datetime, timedelta

        manager = CacheManager()
        await manager.set("key1", "value1", ttl_seconds=3600)
        
        # Manually expire the entry
        async with manager._lock:
            manager._cache["key1"].expires_at = datetime.utcnow() - timedelta(hours=1)
        
        result = await manager.get("key1")
        assert result is None

    @pytest.mark.asyncio
    async def test_delete(self) -> None:
        """Test deleting entries."""
        from services.performance.cache import CacheManager

        manager = CacheManager()
        await manager.set("key1", "value1")
        
        deleted = await manager.delete("key1")
        assert deleted is True
        
        result = await manager.get("key1")
        assert result is None

    @pytest.mark.asyncio
    async def test_delete_nonexistent(self) -> None:
        """Test deleting non-existent key."""
        from services.performance.cache import CacheManager

        manager = CacheManager()
        deleted = await manager.delete("nonexistent")
        assert deleted is False

    @pytest.mark.asyncio
    async def test_clear_all(self) -> None:
        """Test clearing all entries."""
        from services.performance.cache import CacheManager

        manager = CacheManager()
        await manager.set("key1", "value1")
        await manager.set("key2", "value2")
        
        count = await manager.clear()
        assert count == 2
        
        stats = manager.get_stats()
        assert stats.total_entries == 0

    @pytest.mark.asyncio
    async def test_clear_pattern(self) -> None:
        """Test clearing entries by pattern."""
        from services.performance.cache import CacheManager

        manager = CacheManager()
        await manager.set("user:1", "value1")
        await manager.set("user:2", "value2")
        await manager.set("other:1", "value3")
        
        count = await manager.clear(pattern="user:")
        assert count == 2
        
        # "other:1" should remain
        result = await manager.get("other:1")
        assert result == "value3"

    @pytest.mark.asyncio
    async def test_stats_tracking(self) -> None:
        """Test statistics tracking."""
        from services.performance.cache import CacheManager

        manager = CacheManager()
        await manager.set("key1", "value1")
        
        await manager.get("key1")  # Hit
        await manager.get("key1")  # Hit
        await manager.get("nonexistent")  # Miss
        
        stats = manager.get_stats()
        assert stats.total_hits == 2
        assert stats.total_misses == 1

    @pytest.mark.asyncio
    async def test_max_entries_eviction(self) -> None:
        """Test eviction when max entries reached."""
        from services.performance.cache import CacheManager

        manager = CacheManager(max_entries=2)
        await manager.set("key1", "value1")
        await manager.set("key2", "value2")
        await manager.set("key3", "value3")  # Should evict oldest
        
        stats = manager.get_stats()
        assert stats.total_entries == 2

    @pytest.mark.asyncio
    async def test_cleanup_expired(self) -> None:
        """Test cleanup of expired entries."""
        from services.performance.cache import CacheManager
        from datetime import datetime, timedelta

        manager = CacheManager()
        await manager.set("key1", "value1", ttl_seconds=3600)
        await manager.set("key2", "value2", ttl_seconds=3600)
        
        # Manually expire one entry
        async with manager._lock:
            manager._cache["key1"].expires_at = datetime.utcnow() - timedelta(hours=1)
        
        count = await manager.cleanup_expired()
        assert count == 1
        
        # key2 should still exist
        result = await manager.get("key2")
        assert result == "value2"


class TestTokenUsage:
    """Tests for TokenUsage dataclass."""

    def test_usage_creation(self) -> None:
        """Test token usage creation."""
        from services.performance.token_tracker import TokenUsage

        usage = TokenUsage(
            prompt_tokens=100,
            completion_tokens=50,
            model="test-model",
        )
        assert usage.prompt_tokens == 100
        assert usage.completion_tokens == 50
        assert usage.total_tokens == 150

    def test_usage_total_calculation(self) -> None:
        """Test total tokens calculation."""
        from services.performance.token_tracker import TokenUsage

        usage = TokenUsage(prompt_tokens=100, completion_tokens=50)
        assert usage.total_tokens == 150


class TestUserUsageStats:
    """Tests for UserUsageStats dataclass."""

    def test_add_usage(self) -> None:
        """Test adding usage to stats."""
        from services.performance.token_tracker import TokenUsage, UserUsageStats

        stats = UserUsageStats(user_id="user1")
        
        usage1 = TokenUsage(prompt_tokens=100, completion_tokens=50)
        stats.add_usage(usage1)
        
        assert stats.total_tokens == 150
        assert stats.total_requests == 1

    def test_average_tokens(self) -> None:
        """Test average tokens calculation."""
        from services.performance.token_tracker import TokenUsage, UserUsageStats

        stats = UserUsageStats(user_id="user1")
        
        usage1 = TokenUsage(prompt_tokens=100, completion_tokens=50)
        usage2 = TokenUsage(prompt_tokens=200, completion_tokens=100)
        stats.add_usage(usage1)
        stats.add_usage(usage2)
        
        assert stats.average_tokens_per_request == 225.0


class TestTokenTracker:
    """Tests for TokenTracker."""

    def test_tracker_creation(self) -> None:
        """Test token tracker creation."""
        from services.performance.token_tracker import TokenTracker

        tracker = TokenTracker(
            daily_token_limit=100000,
            monthly_token_limit=3000000,
        )
        assert tracker.daily_token_limit == 100000
        assert tracker.monthly_token_limit == 3000000

    def test_record_usage(self) -> None:
        """Test recording token usage."""
        from services.performance.token_tracker import TokenTracker

        tracker = TokenTracker()
        usage = tracker.record_usage(
            user_id="user1",
            prompt_tokens=100,
            completion_tokens=50,
            model="test-model",
        )
        
        assert usage.prompt_tokens == 100
        assert usage.completion_tokens == 50
        assert usage.estimated_cost_cents >= 0

    def test_check_limit_within(self) -> None:
        """Test limit check when within limits."""
        from services.performance.token_tracker import TokenTracker

        tracker = TokenTracker(daily_token_limit=100000)
        
        within, reason = tracker.check_limit("user1", estimated_tokens=1000)
        assert within is True

    def test_check_limit_exceeded(self) -> None:
        """Test limit check when exceeded."""
        from services.performance.token_tracker import TokenTracker

        tracker = TokenTracker(daily_token_limit=100)
        
        # Record usage to exceed limit
        tracker.record_usage("user1", prompt_tokens=80, completion_tokens=30)
        
        within, reason = tracker.check_limit("user1", estimated_tokens=10)
        assert within is False
        assert "Daily" in reason

    def test_get_user_stats(self) -> None:
        """Test getting user stats."""
        from services.performance.token_tracker import TokenTracker

        tracker = TokenTracker()
        tracker.record_usage("user1", prompt_tokens=100, completion_tokens=50)
        
        stats = tracker.get_user_stats("user1")
        assert stats is not None
        assert stats.total_tokens == 150

    def test_get_daily_usage(self) -> None:
        """Test getting daily usage."""
        from services.performance.token_tracker import TokenTracker

        tracker = TokenTracker()
        tracker.record_usage("user1", prompt_tokens=100, completion_tokens=50)
        
        daily = tracker.get_daily_usage("user1")
        assert daily == 150

    def test_get_remaining_daily(self) -> None:
        """Test getting remaining daily tokens."""
        from services.performance.token_tracker import TokenTracker

        tracker = TokenTracker(daily_token_limit=1000)
        tracker.record_usage("user1", prompt_tokens=100, completion_tokens=50)
        
        remaining = tracker.get_remaining_daily("user1")
        assert remaining == 850

    def test_global_stats(self) -> None:
        """Test getting global stats."""
        from services.performance.token_tracker import TokenTracker

        tracker = TokenTracker()
        tracker.record_usage("user1", prompt_tokens=100, completion_tokens=50)
        tracker.record_usage("user2", prompt_tokens=200, completion_tokens=100)
        
        stats = tracker.get_global_stats()
        assert stats["total_users"] == 2
        assert stats["total_tokens"] == 450
        assert stats["total_requests"] == 2


class TestRateLimitConfig:
    """Tests for RateLimitConfig."""

    def test_config_defaults(self) -> None:
        """Test default configuration."""
        from services.performance.rate_limiter import RateLimitConfig

        config = RateLimitConfig()
        assert config.requests_per_minute == 60
        assert config.requests_per_hour == 1000
        assert config.requests_per_day == 10000


class TestRateLimiter:
    """Tests for RateLimiter."""

    @pytest.mark.asyncio
    async def test_limiter_creation(self) -> None:
        """Test rate limiter creation."""
        from services.performance.rate_limiter import RateLimiter

        limiter = RateLimiter()
        assert limiter.default_config is not None

    @pytest.mark.asyncio
    async def test_check_allowed(self) -> None:
        """Test rate limit check when allowed."""
        from services.performance.rate_limiter import RateLimiter

        limiter = RateLimiter()
        result = await limiter.check("user1")
        
        assert result.allowed is True
        assert result.remaining_minute > 0

    @pytest.mark.asyncio
    async def test_check_exceeded(self) -> None:
        """Test rate limit check when exceeded."""
        from services.performance.rate_limiter import RateLimiter, RateLimitConfig

        config = RateLimitConfig(requests_per_minute=2)
        limiter = RateLimiter(default_config=config)
        
        # Make requests to exceed limit
        await limiter.record("user1")
        await limiter.record("user1")
        
        result = await limiter.check("user1")
        assert result.allowed is False
        assert "per minute" in result.reason

    @pytest.mark.asyncio
    async def test_check_and_record(self) -> None:
        """Test combined check and record."""
        from services.performance.rate_limiter import RateLimiter

        limiter = RateLimiter()
        
        result = await limiter.check_and_record("user1")
        assert result.allowed is True
        
        usage = await limiter.get_usage("user1")
        assert usage["minute"] == 1

    @pytest.mark.asyncio
    async def test_endpoint_specific_limits(self) -> None:
        """Test endpoint-specific rate limits."""
        from services.performance.rate_limiter import RateLimiter, RateLimitConfig

        limiter = RateLimiter()
        limiter.configure_endpoint(
            "slow_endpoint",
            RateLimitConfig(requests_per_minute=1),
        )
        
        # First request allowed
        result1 = await limiter.check_and_record("user1", "slow_endpoint")
        assert result1.allowed is True
        
        # Second request blocked
        result2 = await limiter.check("user1", "slow_endpoint")
        assert result2.allowed is False

    @pytest.mark.asyncio
    async def test_reset(self) -> None:
        """Test resetting rate limits."""
        from services.performance.rate_limiter import RateLimiter

        limiter = RateLimiter()
        await limiter.record("user1")
        await limiter.record("user1")
        
        usage_before = await limiter.get_usage("user1")
        assert usage_before["minute"] == 2
        
        await limiter.reset("user1")
        
        usage_after = await limiter.get_usage("user1")
        assert usage_after["minute"] == 0

    @pytest.mark.asyncio
    async def test_retry_after(self) -> None:
        """Test retry-after header value."""
        from services.performance.rate_limiter import RateLimiter, RateLimitConfig

        config = RateLimitConfig(requests_per_minute=1)
        limiter = RateLimiter(default_config=config)
        
        await limiter.record("user1")
        
        result = await limiter.check("user1")
        assert result.allowed is False
        assert result.retry_after_seconds is not None
        assert result.retry_after_seconds > 0

