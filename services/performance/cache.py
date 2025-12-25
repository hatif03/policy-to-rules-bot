"""
Caching layer for performance optimization.

Provides:
- In-memory caching with TTL
- Function result caching decorator
- Cache invalidation
- Memory usage tracking
"""

import asyncio
import functools
import hashlib
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Optional, TypeVar, Union

from config import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


@dataclass
class CacheEntry:
    """Single cache entry with metadata."""
    
    key: str
    value: Any
    created_at: datetime = field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None
    hits: int = 0
    size_bytes: int = 0
    
    @property
    def is_expired(self) -> bool:
        """Check if entry has expired."""
        if self.expires_at is None:
            return False
        return datetime.utcnow() > self.expires_at
    
    @property
    def age_seconds(self) -> float:
        """Get entry age in seconds."""
        return (datetime.utcnow() - self.created_at).total_seconds()


@dataclass
class CacheStats:
    """Cache statistics."""
    
    total_entries: int = 0
    total_hits: int = 0
    total_misses: int = 0
    total_evictions: int = 0
    memory_bytes: int = 0
    
    @property
    def hit_rate(self) -> float:
        """Calculate cache hit rate."""
        total = self.total_hits + self.total_misses
        if total == 0:
            return 0.0
        return self.total_hits / total


class CacheManager:
    """
    In-memory cache manager with TTL support.
    
    Features:
    - Configurable TTL per entry
    - LRU-like eviction
    - Memory usage tracking
    - Automatic cleanup
    """
    
    def __init__(
        self,
        max_entries: int = 1000,
        max_memory_mb: float = 100.0,
        default_ttl_seconds: int = 3600,
        cleanup_interval_seconds: int = 300,
    ):
        """
        Initialize cache manager.
        
        Args:
            max_entries: Maximum number of entries
            max_memory_mb: Maximum memory usage in MB
            default_ttl_seconds: Default TTL for entries
            cleanup_interval_seconds: Interval for cleanup task
        """
        self.max_entries = max_entries
        self.max_memory_bytes = int(max_memory_mb * 1024 * 1024)
        self.default_ttl_seconds = default_ttl_seconds
        self.cleanup_interval_seconds = cleanup_interval_seconds
        
        self._cache: dict[str, CacheEntry] = {}
        self._stats = CacheStats()
        self._lock = asyncio.Lock()
        self._cleanup_task: Optional[asyncio.Task] = None
        
        logger.info(
            "Cache manager initialized",
            max_entries=max_entries,
            max_memory_mb=max_memory_mb,
            default_ttl=default_ttl_seconds,
        )
    
    def _estimate_size(self, obj: Any) -> int:
        """Estimate object size in bytes."""
        try:
            # Try JSON serialization for size estimation
            json_str = json.dumps(obj, default=str)
            return len(json_str.encode())
        except (TypeError, ValueError):
            # Fall back to sys.getsizeof
            return sys.getsizeof(obj)
    
    def _generate_key(self, *args: Any, **kwargs: Any) -> str:
        """Generate cache key from arguments."""
        key_data = json.dumps(
            {"args": args, "kwargs": kwargs},
            sort_keys=True,
            default=str,
        )
        return hashlib.sha256(key_data.encode()).hexdigest()[:32]
    
    async def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache.
        
        Args:
            key: Cache key
            
        Returns:
            Cached value or None if not found/expired
        """
        async with self._lock:
            entry = self._cache.get(key)
            
            if entry is None:
                self._stats.total_misses += 1
                return None
            
            if entry.is_expired:
                del self._cache[key]
                self._stats.memory_bytes -= entry.size_bytes
                self._stats.total_misses += 1
                return None
            
            entry.hits += 1
            self._stats.total_hits += 1
            return entry.value
    
    async def set(
        self,
        key: str,
        value: Any,
        ttl_seconds: Optional[int] = None,
    ) -> None:
        """
        Set value in cache.
        
        Args:
            key: Cache key
            value: Value to cache
            ttl_seconds: TTL in seconds (uses default if not specified)
        """
        ttl = ttl_seconds or self.default_ttl_seconds
        size = self._estimate_size(value)
        
        async with self._lock:
            # Check if we need to evict entries
            await self._evict_if_needed(size)
            
            # Remove existing entry if present
            if key in self._cache:
                old_entry = self._cache[key]
                self._stats.memory_bytes -= old_entry.size_bytes
            
            # Create new entry
            entry = CacheEntry(
                key=key,
                value=value,
                expires_at=datetime.utcnow() + timedelta(seconds=ttl),
                size_bytes=size,
            )
            
            self._cache[key] = entry
            self._stats.total_entries = len(self._cache)
            self._stats.memory_bytes += size
    
    async def delete(self, key: str) -> bool:
        """
        Delete entry from cache.
        
        Args:
            key: Cache key
            
        Returns:
            True if entry was deleted
        """
        async with self._lock:
            if key in self._cache:
                entry = self._cache.pop(key)
                self._stats.memory_bytes -= entry.size_bytes
                self._stats.total_entries = len(self._cache)
                return True
            return False
    
    async def clear(self, pattern: Optional[str] = None) -> int:
        """
        Clear cache entries.
        
        Args:
            pattern: Optional prefix pattern to match
            
        Returns:
            Number of entries cleared
        """
        async with self._lock:
            if pattern is None:
                count = len(self._cache)
                self._cache.clear()
                self._stats.memory_bytes = 0
                self._stats.total_entries = 0
                return count
            
            # Clear matching keys
            keys_to_delete = [k for k in self._cache if k.startswith(pattern)]
            for key in keys_to_delete:
                entry = self._cache.pop(key)
                self._stats.memory_bytes -= entry.size_bytes
            
            self._stats.total_entries = len(self._cache)
            return len(keys_to_delete)
    
    async def _evict_if_needed(self, required_size: int) -> None:
        """Evict entries if needed to make room."""
        # Check entry count
        while len(self._cache) >= self.max_entries:
            self._evict_oldest()
        
        # Check memory
        while self._stats.memory_bytes + required_size > self.max_memory_bytes:
            if not self._cache:
                break
            self._evict_oldest()
    
    def _evict_oldest(self) -> None:
        """Evict oldest entry."""
        if not self._cache:
            return
        
        # Find oldest entry (LRU-like based on creation time)
        oldest_key = min(self._cache.keys(), key=lambda k: self._cache[k].created_at)
        entry = self._cache.pop(oldest_key)
        self._stats.memory_bytes -= entry.size_bytes
        self._stats.total_evictions += 1
    
    async def cleanup_expired(self) -> int:
        """
        Remove expired entries.
        
        Returns:
            Number of entries removed
        """
        async with self._lock:
            expired_keys = [k for k, v in self._cache.items() if v.is_expired]
            
            for key in expired_keys:
                entry = self._cache.pop(key)
                self._stats.memory_bytes -= entry.size_bytes
            
            self._stats.total_entries = len(self._cache)
            
            if expired_keys:
                logger.debug("Cache cleanup", removed=len(expired_keys))
            
            return len(expired_keys)
    
    def get_stats(self) -> CacheStats:
        """Get cache statistics."""
        return self._stats
    
    async def start_cleanup_task(self) -> None:
        """Start background cleanup task."""
        if self._cleanup_task is None:
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())
            logger.info("Cache cleanup task started")
    
    async def stop_cleanup_task(self) -> None:
        """Stop background cleanup task."""
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
            self._cleanup_task = None
            logger.info("Cache cleanup task stopped")
    
    async def _cleanup_loop(self) -> None:
        """Background cleanup loop."""
        while True:
            try:
                await asyncio.sleep(self.cleanup_interval_seconds)
                await self.cleanup_expired()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Cache cleanup error", error=str(e))


# Global cache manager instance
_cache_manager: Optional[CacheManager] = None


def get_cache_manager() -> CacheManager:
    """Get or create the global cache manager instance."""
    global _cache_manager
    
    if _cache_manager is None:
        _cache_manager = CacheManager()
    
    return _cache_manager


def cache_result(
    ttl_seconds: int = 3600,
    key_prefix: str = "",
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """
    Decorator to cache function results.
    
    Args:
        ttl_seconds: Cache TTL in seconds
        key_prefix: Prefix for cache keys
        
    Returns:
        Decorator function
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> T:
            cache = get_cache_manager()
            
            # Generate cache key
            key = f"{key_prefix}:{func.__name__}:{cache._generate_key(*args, **kwargs)}"
            
            # Check cache
            cached = await cache.get(key)
            if cached is not None:
                return cached
            
            # Call function
            result = await func(*args, **kwargs)
            
            # Store in cache
            await cache.set(key, result, ttl_seconds)
            
            return result
        
        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> T:
            # For sync functions, use a simple dict cache
            cache_key = f"{key_prefix}:{func.__name__}:{json.dumps((args, kwargs), default=str)}"
            
            if not hasattr(func, "_cache"):
                func._cache = {}  # type: ignore
            
            if cache_key in func._cache:  # type: ignore
                entry = func._cache[cache_key]  # type: ignore
                if datetime.utcnow() < entry["expires_at"]:
                    return entry["value"]
            
            result = func(*args, **kwargs)
            func._cache[cache_key] = {  # type: ignore
                "value": result,
                "expires_at": datetime.utcnow() + timedelta(seconds=ttl_seconds),
            }
            
            return result
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper  # type: ignore
        return sync_wrapper  # type: ignore
    
    return decorator

