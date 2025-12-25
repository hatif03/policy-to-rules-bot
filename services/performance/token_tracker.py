"""
Token and cost tracking for LLM usage.

Provides:
- Token usage tracking per user/session
- Cost estimation
- Usage limits enforcement
- Usage analytics
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional

from config import get_logger

logger = get_logger(__name__)


@dataclass
class TokenUsage:
    """Token usage record."""
    
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    model: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    
    # Cost estimation (in USD cents)
    estimated_cost_cents: float = 0.0
    
    def __post_init__(self) -> None:
        if self.total_tokens == 0:
            self.total_tokens = self.prompt_tokens + self.completion_tokens


@dataclass
class UserUsageStats:
    """User token usage statistics."""
    
    user_id: str
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    total_requests: int = 0
    total_estimated_cost_cents: float = 0.0
    first_request: Optional[datetime] = None
    last_request: Optional[datetime] = None
    
    def add_usage(self, usage: TokenUsage) -> None:
        """Add usage record."""
        self.total_prompt_tokens += usage.prompt_tokens
        self.total_completion_tokens += usage.completion_tokens
        self.total_tokens += usage.total_tokens
        self.total_requests += 1
        self.total_estimated_cost_cents += usage.estimated_cost_cents
        
        if self.first_request is None:
            self.first_request = usage.timestamp
        self.last_request = usage.timestamp
    
    @property
    def average_tokens_per_request(self) -> float:
        """Calculate average tokens per request."""
        if self.total_requests == 0:
            return 0.0
        return self.total_tokens / self.total_requests


# Cost per 1K tokens (in USD cents) - placeholder values
MODEL_COSTS: dict[str, dict[str, float]] = {
    "meta-llama/Llama-3.1-8B-Instruct": {
        "prompt": 0.05,  # $0.0005 per 1K tokens
        "completion": 0.10,  # $0.001 per 1K tokens
    },
    "llama3.1:8b": {
        "prompt": 0.05,
        "completion": 0.10,
    },
    "default": {
        "prompt": 0.10,
        "completion": 0.20,
    },
}


class TokenTracker:
    """
    Tracks token usage and costs for LLM operations.
    
    Features:
    - Per-user usage tracking
    - Cost estimation
    - Usage limits
    - Usage history
    """
    
    def __init__(
        self,
        daily_token_limit: int = 1_000_000,
        monthly_token_limit: int = 30_000_000,
        max_history_days: int = 30,
    ):
        """
        Initialize token tracker.
        
        Args:
            daily_token_limit: Daily token limit per user
            monthly_token_limit: Monthly token limit per user
            max_history_days: Days to keep usage history
        """
        self.daily_token_limit = daily_token_limit
        self.monthly_token_limit = monthly_token_limit
        self.max_history_days = max_history_days
        
        self._user_stats: dict[str, UserUsageStats] = {}
        self._usage_history: list[tuple[str, TokenUsage]] = []
        self._daily_usage: dict[str, int] = {}  # user_id -> tokens today
        self._monthly_usage: dict[str, int] = {}  # user_id -> tokens this month
        
        logger.info(
            "Token tracker initialized",
            daily_limit=daily_token_limit,
            monthly_limit=monthly_token_limit,
        )
    
    def _get_cost_per_1k(self, model: str, token_type: str) -> float:
        """Get cost per 1K tokens for a model."""
        model_costs = MODEL_COSTS.get(model, MODEL_COSTS["default"])
        return model_costs.get(token_type, 0.1)
    
    def estimate_cost(self, usage: TokenUsage) -> float:
        """
        Estimate cost for token usage.
        
        Args:
            usage: Token usage record
            
        Returns:
            Estimated cost in USD cents
        """
        prompt_cost = (usage.prompt_tokens / 1000) * self._get_cost_per_1k(usage.model, "prompt")
        completion_cost = (usage.completion_tokens / 1000) * self._get_cost_per_1k(usage.model, "completion")
        return prompt_cost + completion_cost
    
    def record_usage(
        self,
        user_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        model: str = "default",
    ) -> TokenUsage:
        """
        Record token usage for a user.
        
        Args:
            user_id: User identifier
            prompt_tokens: Input tokens used
            completion_tokens: Output tokens generated
            model: Model used
            
        Returns:
            TokenUsage record
        """
        usage = TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            model=model,
        )
        
        # Estimate cost
        usage.estimated_cost_cents = self.estimate_cost(usage)
        
        # Update user stats
        if user_id not in self._user_stats:
            self._user_stats[user_id] = UserUsageStats(user_id=user_id)
        self._user_stats[user_id].add_usage(usage)
        
        # Update daily/monthly tracking
        today_key = f"{user_id}:{datetime.utcnow().date()}"
        month_key = f"{user_id}:{datetime.utcnow().strftime('%Y-%m')}"
        
        self._daily_usage[today_key] = self._daily_usage.get(today_key, 0) + usage.total_tokens
        self._monthly_usage[month_key] = self._monthly_usage.get(month_key, 0) + usage.total_tokens
        
        # Add to history
        self._usage_history.append((user_id, usage))
        
        # Cleanup old history
        self._cleanup_history()
        
        logger.debug(
            "Token usage recorded",
            user_id=user_id[:8] + "..." if user_id else None,
            tokens=usage.total_tokens,
            cost_cents=f"{usage.estimated_cost_cents:.4f}",
        )
        
        return usage
    
    def check_limit(self, user_id: str, estimated_tokens: int = 0) -> tuple[bool, str]:
        """
        Check if user is within usage limits.
        
        Args:
            user_id: User identifier
            estimated_tokens: Estimated tokens for upcoming request
            
        Returns:
            Tuple of (within_limit, reason)
        """
        today_key = f"{user_id}:{datetime.utcnow().date()}"
        month_key = f"{user_id}:{datetime.utcnow().strftime('%Y-%m')}"
        
        daily_used = self._daily_usage.get(today_key, 0)
        monthly_used = self._monthly_usage.get(month_key, 0)
        
        # Check daily limit
        if daily_used + estimated_tokens > self.daily_token_limit:
            return False, f"Daily token limit exceeded ({daily_used:,}/{self.daily_token_limit:,})"
        
        # Check monthly limit
        if monthly_used + estimated_tokens > self.monthly_token_limit:
            return False, f"Monthly token limit exceeded ({monthly_used:,}/{self.monthly_token_limit:,})"
        
        return True, "Within limits"
    
    def get_user_stats(self, user_id: str) -> Optional[UserUsageStats]:
        """Get usage statistics for a user."""
        return self._user_stats.get(user_id)
    
    def get_daily_usage(self, user_id: str) -> int:
        """Get today's token usage for a user."""
        today_key = f"{user_id}:{datetime.utcnow().date()}"
        return self._daily_usage.get(today_key, 0)
    
    def get_monthly_usage(self, user_id: str) -> int:
        """Get this month's token usage for a user."""
        month_key = f"{user_id}:{datetime.utcnow().strftime('%Y-%m')}"
        return self._monthly_usage.get(month_key, 0)
    
    def get_remaining_daily(self, user_id: str) -> int:
        """Get remaining daily tokens for a user."""
        return max(0, self.daily_token_limit - self.get_daily_usage(user_id))
    
    def get_remaining_monthly(self, user_id: str) -> int:
        """Get remaining monthly tokens for a user."""
        return max(0, self.monthly_token_limit - self.get_monthly_usage(user_id))
    
    def get_global_stats(self) -> dict[str, Any]:
        """Get global usage statistics."""
        total_tokens = sum(s.total_tokens for s in self._user_stats.values())
        total_cost = sum(s.total_estimated_cost_cents for s in self._user_stats.values())
        total_requests = sum(s.total_requests for s in self._user_stats.values())
        
        return {
            "total_users": len(self._user_stats),
            "total_tokens": total_tokens,
            "total_requests": total_requests,
            "total_estimated_cost_usd": total_cost / 100,
            "average_tokens_per_request": total_tokens / total_requests if total_requests > 0 else 0,
        }
    
    def _cleanup_history(self) -> None:
        """Remove old history entries."""
        cutoff = datetime.utcnow() - timedelta(days=self.max_history_days)
        
        # Cleanup usage history
        self._usage_history = [
            (user_id, usage)
            for user_id, usage in self._usage_history
            if usage.timestamp > cutoff
        ]
        
        # Cleanup daily tracking (keep last 7 days)
        week_ago = datetime.utcnow().date() - timedelta(days=7)
        self._daily_usage = {
            k: v for k, v in self._daily_usage.items()
            if k.split(":")[-1] >= str(week_ago)
        }
        
        # Cleanup monthly tracking (keep last 3 months)
        three_months_ago = (datetime.utcnow().replace(day=1) - timedelta(days=90)).strftime("%Y-%m")
        self._monthly_usage = {
            k: v for k, v in self._monthly_usage.items()
            if k.split(":")[-1] >= three_months_ago
        }


# Global token tracker instance
_token_tracker: Optional[TokenTracker] = None


def get_token_tracker() -> TokenTracker:
    """Get or create the global token tracker instance."""
    global _token_tracker
    
    if _token_tracker is None:
        _token_tracker = TokenTracker()
    
    return _token_tracker

