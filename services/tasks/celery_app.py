"""Celery application configuration."""

from celery import Celery
from config import get_settings

def get_redis_url() -> str:
    """Get Redis URL from settings."""
    try:
        settings = get_settings()
        return settings.redis_url
    except Exception:
        # Fallback for when settings aren't available
        return "redis://redis:6379/0"

# Create Celery app
celery_app = Celery(
    "policy_to_rules",
    broker=get_redis_url(),
    backend=get_redis_url(),
)

# Celery configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max
    task_soft_time_limit=3300,  # 55 minutes soft limit
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=50,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    result_expires=3600,  # Results expire after 1 hour
)

