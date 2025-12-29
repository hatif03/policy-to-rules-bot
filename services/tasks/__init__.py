"""Celery tasks for background processing."""

from services.tasks.celery_app import celery_app
from services.tasks.document_tasks import process_document_task

__all__ = ["celery_app", "process_document_task"]



