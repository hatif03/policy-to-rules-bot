"""Celery tasks for document processing."""

import asyncio
from typing import Any

from config import get_logger
from services.document.processor import get_document_processor
from services.tasks.celery_app import celery_app

logger = get_logger(__name__)


def run_async(coro: Any) -> Any:
    """Helper to run async code in Celery task."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    if loop.is_running():
        # If loop is already running, we need to use a different approach
        import nest_asyncio
        nest_asyncio.apply()
        return loop.run_until_complete(coro)
    else:
        return loop.run_until_complete(coro)


@celery_app.task(name="process_document", bind=True, max_retries=3)
def process_document_task(self, document_id: str) -> dict[str, Any]:
    """
    Celery task to process a document in the background.
    
    Args:
        document_id: Document UUID to process
        
    Returns:
        Processing result dictionary
    """
    try:
        logger.info(
            "Celery task started for document processing",
            document_id=document_id,
            task_id=self.request.id,
        )
        
        # Get processor and run async processing
        processor = get_document_processor()
        result = run_async(processor.process_document(document_id))
        
        logger.info(
            "Celery task completed successfully",
            document_id=document_id,
            task_id=self.request.id,
            success=result.get("success", False),
        )
        
        return result
        
    except Exception as e:
        logger.exception(
            "Celery task failed",
            document_id=document_id,
            task_id=self.request.id,
            error=str(e),
            error_type=type(e).__name__,
        )
        
        # Retry with exponential backoff
        try:
            raise self.retry(exc=e, countdown=60 * (2 ** self.request.retries))
        except self.MaxRetriesExceededError:
            logger.error(
                "Celery task exceeded max retries",
                document_id=document_id,
                task_id=self.request.id,
            )
            raise

