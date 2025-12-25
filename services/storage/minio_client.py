"""
MinIO/S3 client for file storage operations.
Provides async-friendly wrapper around the MinIO SDK.
"""

import hashlib
import io
import uuid
from datetime import timedelta
from pathlib import Path
from typing import BinaryIO

from minio import Minio
from minio.error import S3Error

from config import settings, get_logger

logger = get_logger(__name__)


class MinIOClient:
    """
    Client for MinIO/S3 storage operations.
    Provides file upload, download, and management functionality.
    """

    def __init__(
        self,
        endpoint: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        secure: bool | None = None,
    ) -> None:
        """
        Initialize MinIO client.

        Args:
            endpoint: MinIO endpoint (defaults to settings)
            access_key: MinIO access key (defaults to settings)
            secret_key: MinIO secret key (defaults to settings)
            secure: Use HTTPS (defaults to settings)
        """
        self._endpoint = endpoint or settings.minio_endpoint
        self._access_key = access_key or settings.minio_access_key
        self._secret_key = secret_key or settings.minio_secret_key
        self._secure = secure if secure is not None else settings.minio_secure

        self._client: Minio | None = None
        self._initialized = False

    def init(self) -> None:
        """Initialize the MinIO client and ensure buckets exist."""
        if self._initialized:
            logger.warning("MinIO client already initialized")
            return

        logger.info(
            "Initializing MinIO client",
            endpoint=self._endpoint,
            secure=self._secure,
        )

        self._client = Minio(
            self._endpoint,
            access_key=self._access_key,
            secret_key=self._secret_key,
            secure=self._secure,
        )

        # Ensure required buckets exist
        self._ensure_buckets()
        self._initialized = True
        logger.info("MinIO client initialized successfully")

    def _ensure_buckets(self) -> None:
        """Ensure all required buckets exist."""
        buckets = [
            settings.minio_bucket_documents,
            settings.minio_bucket_artifacts,
            settings.minio_bucket_temp,
        ]

        for bucket in buckets:
            try:
                if not self._client.bucket_exists(bucket):
                    self._client.make_bucket(bucket)
                    logger.info(f"Created bucket: {bucket}")
                else:
                    logger.debug(f"Bucket already exists: {bucket}")
            except S3Error as e:
                logger.error(f"Failed to create bucket {bucket}", error=str(e))
                raise

    @property
    def client(self) -> Minio:
        """Get the underlying MinIO client."""
        if self._client is None:
            raise RuntimeError("MinIO client not initialized. Call init() first.")
        return self._client

    @property
    def is_initialized(self) -> bool:
        """Check if the client is initialized."""
        return self._initialized

    def upload_file(
        self,
        bucket: str,
        object_name: str,
        file_data: BinaryIO | bytes,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> tuple[str, str, int]:
        """
        Upload a file to MinIO.

        Args:
            bucket: Target bucket name
            object_name: Object name in the bucket
            file_data: File data (binary stream or bytes)
            content_type: MIME type of the file
            metadata: Optional metadata to attach to the object

        Returns:
            Tuple of (storage_path, content_hash, file_size)
        """
        if isinstance(file_data, bytes):
            file_data = io.BytesIO(file_data)

        # Calculate hash and size
        file_data.seek(0)
        content = file_data.read()
        content_hash = hashlib.sha256(content).hexdigest()
        file_size = len(content)
        file_data.seek(0)

        # Upload to MinIO
        try:
            self.client.put_object(
                bucket_name=bucket,
                object_name=object_name,
                data=file_data,
                length=file_size,
                content_type=content_type,
                metadata=metadata,
            )
            storage_path = f"{bucket}/{object_name}"
            logger.info(
                "File uploaded successfully",
                bucket=bucket,
                object_name=object_name,
                size=file_size,
            )
            return storage_path, content_hash, file_size
        except S3Error as e:
            logger.error(
                "Failed to upload file",
                bucket=bucket,
                object_name=object_name,
                error=str(e),
            )
            raise

    def upload_document(
        self,
        file_data: BinaryIO | bytes,
        original_filename: str,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> tuple[str, str, str, int]:
        """
        Upload a document to the documents bucket.

        Args:
            file_data: File data (binary stream or bytes)
            original_filename: Original filename
            content_type: MIME type of the file
            metadata: Optional metadata

        Returns:
            Tuple of (filename, storage_path, content_hash, file_size)
        """
        # Generate unique filename
        extension = Path(original_filename).suffix
        filename = f"{uuid.uuid4()}{extension}"

        storage_path, content_hash, file_size = self.upload_file(
            bucket=settings.minio_bucket_documents,
            object_name=filename,
            file_data=file_data,
            content_type=content_type,
            metadata=metadata,
        )

        return filename, storage_path, content_hash, file_size

    def download_file(self, bucket: str, object_name: str) -> bytes:
        """
        Download a file from MinIO.

        Args:
            bucket: Bucket name
            object_name: Object name

        Returns:
            File content as bytes
        """
        try:
            response = self.client.get_object(bucket, object_name)
            content = response.read()
            response.close()
            response.release_conn()
            return content
        except S3Error as e:
            logger.error(
                "Failed to download file",
                bucket=bucket,
                object_name=object_name,
                error=str(e),
            )
            raise

    def download_document(self, storage_path: str) -> bytes:
        """
        Download a document by its storage path.

        Args:
            storage_path: Storage path in format "bucket/object_name"

        Returns:
            File content as bytes
        """
        parts = storage_path.split("/", 1)
        if len(parts) != 2:
            raise ValueError(f"Invalid storage path: {storage_path}")
        bucket, object_name = parts
        return self.download_file(bucket, object_name)

    def get_presigned_url(
        self,
        bucket: str,
        object_name: str,
        expires: timedelta = timedelta(hours=1),
    ) -> str:
        """
        Generate a presigned URL for downloading a file.

        Args:
            bucket: Bucket name
            object_name: Object name
            expires: URL expiration time

        Returns:
            Presigned URL string
        """
        try:
            return self.client.presigned_get_object(
                bucket_name=bucket,
                object_name=object_name,
                expires=expires,
            )
        except S3Error as e:
            logger.error(
                "Failed to generate presigned URL",
                bucket=bucket,
                object_name=object_name,
                error=str(e),
            )
            raise

    def delete_file(self, bucket: str, object_name: str) -> None:
        """
        Delete a file from MinIO.

        Args:
            bucket: Bucket name
            object_name: Object name
        """
        try:
            self.client.remove_object(bucket, object_name)
            logger.info(
                "File deleted successfully",
                bucket=bucket,
                object_name=object_name,
            )
        except S3Error as e:
            logger.error(
                "Failed to delete file",
                bucket=bucket,
                object_name=object_name,
                error=str(e),
            )
            raise

    def delete_document(self, storage_path: str) -> None:
        """
        Delete a document by its storage path.

        Args:
            storage_path: Storage path in format "bucket/object_name"
        """
        parts = storage_path.split("/", 1)
        if len(parts) != 2:
            raise ValueError(f"Invalid storage path: {storage_path}")
        bucket, object_name = parts
        self.delete_file(bucket, object_name)

    def file_exists(self, bucket: str, object_name: str) -> bool:
        """
        Check if a file exists in MinIO.

        Args:
            bucket: Bucket name
            object_name: Object name

        Returns:
            True if file exists, False otherwise
        """
        try:
            self.client.stat_object(bucket, object_name)
            return True
        except S3Error:
            return False

    def check_health(self) -> tuple[bool, str | None]:
        """
        Check MinIO connectivity for health checks.

        Returns:
            Tuple of (is_healthy, error_message)
        """
        if not self._initialized:
            return False, "MinIO client not initialized"

        try:
            # Try to list buckets as a health check
            self.client.list_buckets()
            return True, None
        except Exception as e:
            logger.error("MinIO health check failed", error=str(e))
            return False, str(e)


# Global MinIO client instance
_minio_client: MinIOClient | None = None


def get_minio_client() -> MinIOClient:
    """
    Get the global MinIO client instance.

    Returns:
        MinIOClient instance

    Raises:
        RuntimeError: If MinIO client is not initialized
    """
    if _minio_client is None or not _minio_client.is_initialized:
        raise RuntimeError("MinIO client not initialized. Call init_minio() first.")
    return _minio_client


def init_minio() -> MinIOClient:
    """
    Initialize the global MinIO client.

    Returns:
        Initialized MinIOClient instance
    """
    global _minio_client
    if _minio_client is None:
        _minio_client = MinIOClient()
    if not _minio_client.is_initialized:
        _minio_client.init()
    return _minio_client


async def check_minio_health() -> tuple[bool, str | None]:
    """
    Check MinIO health for health check endpoints.

    Returns:
        Tuple of (is_healthy, error_message)
    """
    global _minio_client
    if _minio_client is None:
        return False, "MinIO client not initialized"
    return _minio_client.check_health()

