"""
Artifact storage service for storing generated code files (DMN, Drools, Blaze, Python, Java).
"""

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_logger, settings
from database.connection import db_manager
from database.models import Artifact, ArtifactType, Document
from services.storage.minio_client import get_minio_client

logger = get_logger(__name__)


class ArtifactStorageService:
    """
    Service for storing and retrieving generated artifacts.
    
    Handles:
    - Uploading generated files to MinIO
    - Creating database records
    - Generating presigned URLs for download
    """

    def __init__(self) -> None:
        """Initialize the artifact storage service."""
        self._minio_client = get_minio_client()

    async def store_artifact(
        self,
        document_id: str | uuid.UUID,
        artifact_type: ArtifactType,
        content: str | bytes,
        filename: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Artifact:
        """
        Store an artifact in MinIO and create database record.

        Args:
            document_id: Document ID this artifact belongs to
            document_id: Document UUID
            artifact_type: Type of artifact (DMN, Drools, Blaze, Python, Java)
            content: File content (string or bytes)
            filename: Optional filename (auto-generated if not provided)
            metadata: Optional metadata to store

        Returns:
            Artifact database record
        """
        document_id_uuid = uuid.UUID(str(document_id)) if isinstance(document_id, str) else document_id
        
        # Generate filename if not provided
        if not filename:
            extension_map = {
                ArtifactType.DMN: ".dmn",
                ArtifactType.DROOLS: ".drl",
                ArtifactType.BLAZE: ".py",
                ArtifactType.PYTHON: ".py",
                ArtifactType.JAVA: ".java",
            }
            extension = extension_map.get(artifact_type, ".txt")
            filename = f"{artifact_type.value}_{uuid.uuid4().hex[:8]}{extension}"

        # Convert content to bytes if string
        if isinstance(content, str):
            content_bytes = content.encode("utf-8")
        else:
            content_bytes = content

        # Determine content type
        content_type_map = {
            ArtifactType.DMN: "application/xml",
            ArtifactType.DROOLS: "text/plain",
            ArtifactType.BLAZE: "text/x-python",
            ArtifactType.PYTHON: "text/x-python",
            ArtifactType.JAVA: "text/x-java-source",
        }
        content_type = content_type_map.get(artifact_type, "text/plain")

        # Upload to MinIO
        # Storage path should be relative to bucket (no bucket name in path)
        storage_path = f"{document_id_uuid}/{filename}"
        self._minio_client.upload_file(
            bucket=settings.minio_bucket_artifacts,
            object_name=storage_path,
            file_data=content_bytes,
            content_type=content_type,
        )
        
        # Full storage path for database (bucket/object_name format)
        full_storage_path = f"{settings.minio_bucket_artifacts}/{storage_path}"

        logger.info(
            "Artifact uploaded to MinIO",
            document_id=str(document_id_uuid),
            artifact_type=artifact_type.value,
            filename=filename,
            size=len(content_bytes),
        )

        # Create database record
        async with db_manager.session() as session:
            # Calculate content hash
            import hashlib
            content_hash = hashlib.sha256(content_bytes).hexdigest()
            
            artifact = Artifact(
                id=uuid.uuid4(),
                document_id=document_id_uuid,
                artifact_type=artifact_type,
                filename=filename,
                storage_path=full_storage_path,
                content_hash=content_hash,
                file_size=len(content_bytes),
                content_type=content_type,
                metadata=metadata or {},
                created_at=datetime.now(timezone.utc),
            )
            session.add(artifact)
            await session.commit()
            await session.refresh(artifact)

            logger.info(
                "Artifact record created",
                artifact_id=str(artifact.id),
                document_id=str(document_id_uuid),
            )

            return artifact

    async def get_artifact(self, artifact_id: str | uuid.UUID) -> Artifact | None:
        """
        Get artifact by ID.

        Args:
            artifact_id: Artifact UUID

        Returns:
            Artifact record or None
        """
        artifact_id_uuid = uuid.UUID(str(artifact_id)) if isinstance(artifact_id, str) else artifact_id
        
        async with db_manager.session() as session:
            result = await session.execute(
                select(Artifact).where(Artifact.id == artifact_id_uuid)
            )
            return result.scalar_one_or_none()

    async def list_artifacts(
        self,
        document_id: str | uuid.UUID,
        artifact_type: ArtifactType | None = None,
    ) -> list[Artifact]:
        """
        List artifacts for a document.

        Args:
            document_id: Document UUID
            artifact_type: Optional filter by artifact type

        Returns:
            List of artifact records
        """
        document_id_uuid = uuid.UUID(str(document_id)) if isinstance(document_id, str) else document_id
        
        async with db_manager.session() as session:
            query = select(Artifact).where(Artifact.document_id == document_id_uuid)
            
            if artifact_type:
                query = query.where(Artifact.artifact_type == artifact_type)
            
            query = query.order_by(Artifact.created_at.desc())
            
            result = await session.execute(query)
            return list(result.scalars().all())

    def get_download_url(
        self,
        artifact: Artifact,
        expires_in_seconds: int = 3600,
    ) -> str:
        """
        Get presigned download URL for an artifact.

        Args:
            artifact: Artifact record
            expires_in_seconds: URL expiration time

        Returns:
            Presigned URL
        """
        from datetime import timedelta
        
        url = self._minio_client.get_presigned_url(
            bucket=settings.minio_bucket_artifacts,
            object_name=artifact.storage_path,
            expires=timedelta(seconds=expires_in_seconds),
        )
        
        return url

    def download_artifact(self, artifact: Artifact) -> bytes:
        """
        Download artifact content directly.

        Args:
            artifact: Artifact record

        Returns:
            File content as bytes
        """
        return self._minio_client.download_file(
            bucket=settings.minio_bucket_artifacts,
            object_name=artifact.storage_path,
        )


# Global instance
_artifact_storage: ArtifactStorageService | None = None


def get_artifact_storage() -> ArtifactStorageService:
    """Get the global artifact storage service instance."""
    global _artifact_storage
    if _artifact_storage is None:
        _artifact_storage = ArtifactStorageService()
    return _artifact_storage

