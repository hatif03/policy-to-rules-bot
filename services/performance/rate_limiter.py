"""
Rate limiting for API requests.

Provides:
- Per-user rate limiting
- Sliding window algorithm
- Configurable limits per endpoint
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from config import get_logger

logger = get_logger(__name__)


@dataclass
class RateLimitConfig:
    """Rate limit configuration."""
    
    requests_per_minute: int = 60
    requests_per_hour: int = 1000
    requests_per_day: int = 10000
    burst_size: int = 10


@dataclass
class RateLimitEntry:
    """Rate limit tracking entry."""
    
    minute_requests: list[datetime] = field(default_factory=list)
    hour_requests: list[datetime] = field(default_factory=list)
    day_requests: list[datetime] = field(default_factory=list)
    
    def cleanup(self) -> None:
        """Remove expired entries."""
        now = datetime.utcnow()
        
        self.minute_requests = [
            t for t in self.minute_requests
            if now - t < timedelta(minutes=1)
        ]
        self.hour_requests = [
            t for t in self.hour_requests
            if now - t < timedelta(hours=1)
        ]
        self.day_requests = [
            t for t in self.day_requests
            if now - t < timedelta(days=1)
        ]


@dataclass
class RateLimitResult:
    """Result of rate limit check."""
    
    allowed: bool
    reason: Optional[str] = None
    retry_after_seconds: Optional[int] = None
    remaining_minute: int = 0
    remaining_hour: int = 0
    remaining_day: int = 0


class RateLimiter:
    """
    Rate limiter using sliding window algorithm.
    
    Features:
    - Per-user limits
    - Per-endpoint limits
    - Configurable time windows
    - Burst allowance
    """
    
    def __init__(
        self,
        default_config: Optional[RateLimitConfig] = None,
        endpoint_configs: Optional[dict[str, RateLimitConfig]] = None,
    ):
        """
        Initialize rate limiter.
        
        Args:
            default_config: Default rate limit configuration
            endpoint_configs: Per-endpoint configurations
        """
        self.default_config = default_config or RateLimitConfig()
        self.endpoint_configs = endpoint_configs or {}
        
        self._entries: dict[str, RateLimitEntry] = {}
        self._lock = asyncio.Lock()
        
        logger.info(
            "Rate limiter initialized",
            default_rpm=self.default_config.requests_per_minute,
            endpoints=list(self.endpoint_configs.keys()),
        )
    
    def _get_config(self, endpoint: Optional[str] = None) -> RateLimitConfig:
        """Get configuration for endpoint."""
        if endpoint and endpoint in self.endpoint_configs:
            return self.endpoint_configs[endpoint]
        return self.default_config
    
    def _get_key(self, user_id: str, endpoint: Optional[str] = None) -> str:
        """Generate rate limit key."""
        if endpoint:
            return f"{user_id}:{endpoint}"
        return user_id
    
    async def check(
        self,
        user_id: str,
        endpoint: Optional[str] = None,
    ) -> RateLimitResult:
        """
        Check if request is allowed.
        
        Args:
            user_id: User identifier
            endpoint: Endpoint being accessed
            
        Returns:
            RateLimitResult
        """
        config = self._get_config(endpoint)
        key = self._get_key(user_id, endpoint)
        
        async with self._lock:
            # Get or create entry
            if key not in self._entries:
                self._entries[key] = RateLimitEntry()
            
            entry = self._entries[key]
            entry.cleanup()
            
            # Check limits
            minute_count = len(entry.minute_requests)
            hour_count = len(entry.hour_requests)
            day_count = len(entry.day_requests)
            
            # Calculate remaining
            remaining_minute = config.requests_per_minute - minute_count
            remaining_hour = config.requests_per_hour - hour_count
            remaining_day = config.requests_per_day - day_count
            
            # Check minute limit
            if minute_count >= config.requests_per_minute:
                oldest = min(entry.minute_requests)
                retry_after = int((oldest + timedelta(minutes=1) - datetime.utcnow()).total_seconds()) + 1
                return RateLimitResult(
                    allowed=False,
                    reason="Rate limit exceeded (per minute)",
                    retry_after_seconds=max(1, retry_after),
                    remaining_minute=0,
                    remaining_hour=remaining_hour,
                    remaining_day=remaining_day,
                )
            
            # Check hour limit
            if hour_count >= config.requests_per_hour:
                oldest = min(entry.hour_requests)
                retry_after = int((oldest + timedelta(hours=1) - datetime.utcnow()).total_seconds()) + 1
                return RateLimitResult(
                    allowed=False,
                    reason="Rate limit exceeded (per hour)",
                    retry_after_seconds=max(1, retry_after),
                    remaining_minute=remaining_minute,
                    remaining_hour=0,
                    remaining_day=remaining_day,
                )
            
            # Check day limit
            if day_count >= config.requests_per_day:
                oldest = min(entry.day_requests)
                retry_after = int((oldest + timedelta(days=1) - datetime.utcnow()).total_seconds()) + 1
                return RateLimitResult(
                    allowed=False,
                    reason="Rate limit exceeded (per day)",
                    retry_after_seconds=max(1, retry_after),
                    remaining_minute=remaining_minute,
                    remaining_hour=remaining_hour,
                    remaining_day=0,
                )
            
            return RateLimitResult(
                allowed=True,
                remaining_minute=remaining_minute,
                remaining_hour=remaining_hour,
                remaining_day=remaining_day,
            )
    
    async def record(
        self,
        user_id: str,
        endpoint: Optional[str] = None,
    ) -> None:
        """
        Record a request.
        
        Args:
            user_id: User identifier
            endpoint: Endpoint accessed
        """
        key = self._get_key(user_id, endpoint)
        now = datetime.utcnow()
        
        async with self._lock:
            if key not in self._entries:
                self._entries[key] = RateLimitEntry()
            
            entry = self._entries[key]
            entry.minute_requests.append(now)
            entry.hour_requests.append(now)
            entry.day_requests.append(now)
    
    async def check_and_record(
        self,
        user_id: str,
        endpoint: Optional[str] = None,
    ) -> RateLimitResult:
        """
        Check rate limit and record if allowed.
        
        Args:
            user_id: User identifier
            endpoint: Endpoint being accessed
            
        Returns:
            RateLimitResult
        """
        result = await self.check(user_id, endpoint)
        
        if result.allowed:
            await self.record(user_id, endpoint)
        
        return result
    
    async def reset(self, user_id: str, endpoint: Optional[str] = None) -> None:
        """
        Reset rate limit for a user/endpoint.
        
        Args:
            user_id: User identifier
            endpoint: Endpoint (if None, resets all endpoints)
        """
        async with self._lock:
            if endpoint:
                key = self._get_key(user_id, endpoint)
                self._entries.pop(key, None)
            else:
                # Reset all entries for user
                keys_to_remove = [k for k in self._entries if k.startswith(f"{user_id}:") or k == user_id]
                for key in keys_to_remove:
                    del self._entries[key]
    
    async def get_usage(
        self,
        user_id: str,
        endpoint: Optional[str] = None,
    ) -> dict[str, int]:
        """
        Get current usage for a user.
        
        Args:
            user_id: User identifier
            endpoint: Endpoint
            
        Returns:
            Dictionary with usage counts
        """
        key = self._get_key(user_id, endpoint)
        
        async with self._lock:
            if key not in self._entries:
                return {"minute": 0, "hour": 0, "day": 0}
            
            entry = self._entries[key]
            entry.cleanup()
            
            return {
                "minute": len(entry.minute_requests),
                "hour": len(entry.hour_requests),
                "day": len(entry.day_requests),
            }
    
    def configure_endpoint(
        self,
        endpoint: str,
        config: RateLimitConfig,
    ) -> None:
        """
        Configure rate limits for an endpoint.
        
        Args:
            endpoint: Endpoint path/name
            config: Rate limit configuration
        """
        self.endpoint_configs[endpoint] = config
        logger.info(
            "Endpoint rate limit configured",
            endpoint=endpoint,
            rpm=config.requests_per_minute,
        )


# Global rate limiter instance
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """Get or create the global rate limiter instance."""
    global _rate_limiter
    
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
        
        # Configure endpoint-specific limits
        _rate_limiter.configure_endpoint(
            "extraction",
            RateLimitConfig(
                requests_per_minute=10,
                requests_per_hour=100,
                requests_per_day=1000,
            ),
        )
        _rate_limiter.configure_endpoint(
            "generation",
            RateLimitConfig(
                requests_per_minute=20,
                requests_per_hour=200,
                requests_per_day=2000,
            ),
        )
    
    return _rate_limiter

