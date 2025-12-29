"""
API routes for artifact management and retrieval.
Handles listing, downloading, and managing generated artifacts.
"""

import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.exceptions import NotFoundException
from config import get_logger
from database import get_db_session
from database.models import Artifact, ArtifactType, Document
from services.storage.artifact_storage import get_artifact_storage

router = APIRouter(prefix="/artifacts", tags=["Artifacts"])
logger = get_logger(__name__)


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    summary="List artifacts for a document",
    description="Get all artifacts generated for a specific document.",
)
async def list_artifacts(
    document_id: Annotated[uuid.UUID, Query(description="Document UUID")],
    artifact_type: Annotated[
        ArtifactType | None, Query(description="Filter by artifact type")
    ] = None,
    db: Annotated[AsyncSession, Depends(get_db_session)] = None,
) -> list[dict]:
    """
    List all artifacts for a document.
    
    Returns:
        List of artifact metadata
    """
    # Verify document exists
    doc_result = await db.execute(select(Document).where(Document.id == document_id))
    document = doc_result.scalar_one_or_none()
    
    if document is None:
        raise NotFoundException(resource="Document", resource_id=str(document_id))

    # Get artifacts
    storage_service = get_artifact_storage()
    artifacts = await storage_service.list_artifacts(document_id, artifact_type)

    return [
        {
            "id": str(artifact.id),
            "document_id": str(artifact.document_id),
            "artifact_type": artifact.artifact_type.value,
            "filename": artifact.filename,
            "file_size": artifact.file_size,
            "content_type": artifact.content_type,
            "version": artifact.version,
            "is_valid": artifact.is_valid,
            "created_at": artifact.created_at.isoformat(),
            "metadata": artifact.metadata_ or {},
        }
        for artifact in artifacts
    ]


@router.get(
    "/{artifact_id}",
    status_code=status.HTTP_200_OK,
    summary="Get artifact metadata",
    description="Get metadata for a specific artifact.",
)
async def get_artifact(
    artifact_id: Annotated[uuid.UUID, Path(description="Artifact UUID")],
    db: Annotated[AsyncSession, Depends(get_db_session)] = None,
) -> dict:
    """
    Get artifact metadata by ID.
    
    Returns:
        Artifact metadata
    """
    storage_service = get_artifact_storage()
    artifact = await storage_service.get_artifact(artifact_id)

    if artifact is None:
        raise NotFoundException(resource="Artifact", resource_id=str(artifact_id))

    return {
        "id": str(artifact.id),
        "document_id": str(artifact.document_id),
        "artifact_type": artifact.artifact_type.value,
        "filename": artifact.filename,
        "file_size": artifact.file_size,
        "content_type": artifact.content_type,
        "version": artifact.version,
        "is_valid": artifact.is_valid,
        "validation_errors": artifact.validation_errors,
        "created_at": artifact.created_at.isoformat(),
        "metadata": artifact.metadata_ or {},
    }


@router.get(
    "/{artifact_id}/download",
    status_code=status.HTTP_200_OK,
    summary="Get presigned download URL",
    description="Get a presigned URL for downloading an artifact.",
)
async def get_artifact_download_url(
    artifact_id: Annotated[uuid.UUID, Path(description="Artifact UUID")],
    expires_in: Annotated[int, Query(description="URL expiration in seconds", ge=60, le=86400)] = 3600,
    db: Annotated[AsyncSession, Depends(get_db_session)] = None,
) -> dict:
    """
    Get presigned download URL for an artifact.
    
    Returns:
        Presigned URL and expiration info
    """
    storage_service = get_artifact_storage()
    artifact = await storage_service.get_artifact(artifact_id)

    if artifact is None:
        raise NotFoundException(resource="Artifact", resource_id=str(artifact_id))

    url = storage_service.get_download_url(artifact, expires_in_seconds=expires_in)

    return {
        "artifact_id": str(artifact_id),
        "download_url": url,
        "expires_in_seconds": expires_in,
        "filename": artifact.filename,
    }


@router.get(
    "/{artifact_id}/content",
    status_code=status.HTTP_200_OK,
    summary="Get artifact content directly",
    description="Download artifact content directly (not recommended for large files).",
    response_class=Response,
)
async def get_artifact_content(
    artifact_id: Annotated[uuid.UUID, Path(description="Artifact UUID")],
    db: Annotated[AsyncSession, Depends(get_db_session)] = None,
) -> Response:
    """
    Get artifact content directly.
    
    Returns:
        File content with appropriate content type
    """
    storage_service = get_artifact_storage()
    artifact = await storage_service.get_artifact(artifact_id)

    if artifact is None:
        raise NotFoundException(resource="Artifact", resource_id=str(artifact_id))

    content = storage_service.download_artifact(artifact)

    return Response(
        content=content,
        media_type=artifact.content_type,
        headers={
            "Content-Disposition": f"attachment; filename={artifact.filename}",
        },
    )

