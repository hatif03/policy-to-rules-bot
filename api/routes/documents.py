"""
Document management API endpoints.
Handles document upload, download, and management operations.
"""

import uuid
from datetime import timedelta
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Path, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.exceptions import NotFoundException, SecurityException, ValidationException
from config import get_logger, settings
from database import get_db_session
from database.models import (
    Document,
    DocumentChunk,
    DocumentFormat,
    DocumentStatus,
    ProcessingJob,
    JobStatus,
)
from models.document import (
    DocumentChunkResponse,
    DocumentChunksListResponse,
    DocumentDetailResponse,
    DocumentDownloadResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentUploadResponse,
    DocumentProcessResponse,
)
from services.security import SecurityScanner, get_security_scanner
from services.storage import get_minio_client
from services.document.processor import process_document_task

router = APIRouter(prefix="/documents", tags=["Documents"])
logger = get_logger(__name__)

# Supported MIME types
SUPPORTED_MIME_TYPES = {
    "application/pdf": DocumentFormat.PDF,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": DocumentFormat.DOCX,
    "text/html": DocumentFormat.HTML,
    "application/xhtml+xml": DocumentFormat.HTML,
}

# Maximum file size (100 MB)
MAX_FILE_SIZE = 100 * 1024 * 1024


def get_document_format(content_type: str, filename: str) -> DocumentFormat:
    """
    Determine document format from content type and filename.

    Args:
        content_type: MIME type of the file
        filename: Original filename

    Returns:
        DocumentFormat enum value

    Raises:
        ValidationException: If format is not supported
    """
    # Try content type first
    if content_type in SUPPORTED_MIME_TYPES:
        return SUPPORTED_MIME_TYPES[content_type]

    # Fall back to file extension
    extension = Path(filename).suffix.lower()
    extension_map = {
        ".pdf": DocumentFormat.PDF,
        ".docx": DocumentFormat.DOCX,
        ".html": DocumentFormat.HTML,
        ".htm": DocumentFormat.HTML,
    }

    if extension in extension_map:
        return extension_map[extension]

    raise ValidationException(
        message=f"Unsupported file format: {content_type}",
        details={
            "content_type": content_type,
            "extension": extension,
            "supported_formats": ["pdf", "docx", "html"],
        },
    )


def get_content_type(format: DocumentFormat) -> str:
    """Get MIME type for a document format."""
    content_types = {
        DocumentFormat.PDF: "application/pdf",
        DocumentFormat.DOCX: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        DocumentFormat.HTML: "text/html",
    }
    return content_types.get(format, "application/octet-stream")


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload Document",
    description="Upload a policy document (PDF, DOCX, or HTML) for processing.",
)
async def upload_document(
    file: Annotated[UploadFile, File(description="Document file to upload")],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    background_tasks: BackgroundTasks,
    auto_process: Annotated[bool, Query(description="Automatically process document after upload")] = True,
) -> DocumentUploadResponse:
    """
    Upload a new document for processing.

    The document will be scanned for security threats (malware, PII) before
    being accepted for processing. Supported formats: PDF, DOCX, HTML.
    """
    logger.info(
        "Document upload started",
        filename=file.filename,
        content_type=file.content_type,
    )

    # Validate filename
    if not file.filename:
        raise ValidationException(message="Filename is required")

    # Validate content type
    content_type = file.content_type or "application/octet-stream"
    doc_format = get_document_format(content_type, file.filename)

    # Read file content
    content = await file.read()

    # Validate file size
    if len(content) > MAX_FILE_SIZE:
        raise ValidationException(
            message=f"File size exceeds maximum allowed ({MAX_FILE_SIZE // (1024 * 1024)} MB)",
            details={"file_size": len(content), "max_size": MAX_FILE_SIZE},
        )

    if len(content) == 0:
        raise ValidationException(message="Empty file is not allowed")

    # Security scan (malware detection)
    try:
        security_scanner = get_security_scanner()
        scan_result = security_scanner.scan_file_content(
            content=content,
            filename=file.filename,
            scan_malware=True,
            scan_pii=settings.pii_detection_enabled,  # Use setting from config
        )

        if not scan_result.passed:
            if scan_result.threats:
                # Security threat detected
                threat = scan_result.threats[0]
                logger.warning(
                    "Security threat detected during upload",
                    filename=file.filename,
                    threat_type=threat.threat_type.value,
                    description=threat.description,
                )
                raise SecurityException(
                    message=f"File rejected: {threat.description}",
                    security_type=threat.threat_type.value,
                    details={"threats": [t.description for t in scan_result.threats]},
                )
            elif scan_result.error:
                # Scan error - fail closed for security
                logger.error(
                    "Security scan failed",
                    filename=file.filename,
                    error=scan_result.error,
                )
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Security scan unavailable: {scan_result.error}",
                )
    except SecurityException:
        raise
    except HTTPException:
        raise
    except Exception as e:
        # If security scanner is completely unavailable, log and continue
        # This allows graceful degradation when ClamAV is not running
        logger.warning(
            "Security scanner unavailable, proceeding with upload",
            filename=file.filename,
            error=str(e),
        )

    # Upload to MinIO
    try:
        minio_client = get_minio_client()
        filename, storage_path, content_hash, file_size = minio_client.upload_document(
            file_data=content,
            original_filename=file.filename,
            content_type=get_content_type(doc_format),
            metadata={"original_filename": file.filename},
        )
    except Exception as e:
        logger.error("Failed to upload document to storage", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Storage service unavailable",
        )

    # Create database record
    document = Document(
        filename=filename,
        original_filename=file.filename,
        format=doc_format,
        status=DocumentStatus.UPLOADED,
        file_size=file_size,
        content_hash=content_hash,
        storage_path=storage_path,
    )

    db.add(document)
    await db.commit()
    await db.refresh(document)

    logger.info(
        "Document uploaded successfully",
        document_id=str(document.id),
        filename=filename,
        format=doc_format.value,
        size=file_size,
    )

    # Trigger automatic processing if requested
    if auto_process:
        # Use Celery for background processing
        from services.tasks.document_tasks import process_document_task as celery_process_task
        
        task = celery_process_task.delay(str(document.id))
        message = "Document uploaded successfully. Automatic processing has been triggered."
        logger.info(
            "Celery task triggered for document processing",
            document_id=str(document.id),
            task_id=task.id,
        )
    else:
        message = "Document uploaded successfully. Use POST /documents/{id}/process to start processing."

    return DocumentUploadResponse(
        id=document.id,
        filename=document.filename,
        original_filename=document.original_filename,
        format=document.format,
        status=document.status,
        file_size=document.file_size,
        content_hash=document.content_hash,
        message=message,
    )


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List Documents",
    description="Get a paginated list of all uploaded documents.",
)
async def list_documents(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    page: Annotated[int, Query(ge=1, description="Page number")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
    status_filter: Annotated[
        DocumentStatus | None, Query(description="Filter by status")
    ] = None,
    format_filter: Annotated[
        DocumentFormat | None, Query(description="Filter by format")
    ] = None,
) -> DocumentListResponse:
    """
    Get a paginated list of documents with optional filtering.
    """
    # Build query
    query = select(Document).order_by(Document.created_at.desc())

    if status_filter:
        query = query.where(Document.status == status_filter)
    if format_filter:
        query = query.where(Document.format == format_filter)

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0

    # Apply pagination
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size)

    result = await db.execute(query)
    documents = result.scalars().all()

    # Calculate total pages
    pages = (total + page_size - 1) // page_size

    return DocumentListResponse(
        items=[DocumentResponse.model_validate(doc) for doc in documents],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.get(
    "/{document_id}/chunks",
    response_model=DocumentChunksListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Document Chunks",
    description="Retrieve all chunks for a document, ordered by chunk index.",
)
async def get_document_chunks(
    document_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=1000, description="Maximum number of chunks to return")] = 100,
    offset: Annotated[int, Query(ge=0, description="Number of chunks to skip")] = 0,
) -> DocumentChunksListResponse:
    """
    Retrieve chunks for a document.
    
    Chunks are returned in order of chunk_index, which preserves the document structure.
    Use limit and offset for pagination if there are many chunks.
    """
    # Verify document exists
    result = await db.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()
    
    if document is None:
        raise NotFoundException(resource="Document", resource_id=str(document_id))
    
    # Get total count
    count_result = await db.execute(
        select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == document_id)
    )
    total = count_result.scalar_one() or 0
    
    # Get chunks ordered by index
    chunks_result = await db.execute(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index)
        .limit(limit)
        .offset(offset)
    )
    chunks = chunks_result.scalars().all()
    
    logger.info(
        "Retrieved document chunks",
        document_id=str(document_id),
        chunks_returned=len(chunks),
        total_chunks=total,
        limit=limit,
        offset=offset,
    )
    
    return DocumentChunksListResponse(
        items=[DocumentChunkResponse.model_validate(chunk) for chunk in chunks],
        total=total,
        document_id=document_id,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentDetailResponse,
    summary="Get Document",
    description="Get details of a specific document by ID.",
)
async def get_document(
    document_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> DocumentDetailResponse:
    """
    Get detailed information about a specific document.
    """
    result = await db.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()

    if document is None:
        raise NotFoundException(resource="Document", resource_id=str(document_id))

    # Convert document to dict and handle metadata properly
    doc_dict = {
        "id": document.id,
        "filename": document.filename,
        "original_filename": document.original_filename,
        "format": document.format,
        "status": document.status,
        "file_size": document.file_size,
        "content_hash": document.content_hash,
        "storage_path": document.storage_path,
        "page_count": document.page_count,
        "error_message": document.error_message,
        "uploaded_by": document.uploaded_by,
        "created_at": document.created_at,
        "updated_at": document.updated_at,
        "metadata": document.metadata_ if document.metadata_ else None,
    }
    
    return DocumentDetailResponse.model_validate(doc_dict)


@router.get(
    "/{document_id}/download",
    response_model=DocumentDownloadResponse,
    summary="Download Document",
    description="Get a presigned URL for downloading a document.",
)
async def download_document(
    document_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    expires_in: Annotated[
        int, Query(ge=60, le=86400, description="URL expiration in seconds")
    ] = 3600,
) -> DocumentDownloadResponse:
    """
    Get a presigned URL for downloading a document.
    The URL is valid for the specified duration (default: 1 hour, max: 24 hours).
    """
    result = await db.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()

    if document is None:
        raise NotFoundException(resource="Document", resource_id=str(document_id))

    # Generate presigned URL
    try:
        minio_client = get_minio_client()
        parts = document.storage_path.split("/", 1)
        if len(parts) != 2:
            raise ValueError(f"Invalid storage path: {document.storage_path}")
        bucket, object_name = parts

        download_url = minio_client.get_presigned_url(
            bucket=bucket,
            object_name=object_name,
            expires=timedelta(seconds=expires_in),
        )
    except Exception as e:
        logger.error(
            "Failed to generate download URL",
            document_id=str(document_id),
            error=str(e),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Storage service unavailable",
        )

    return DocumentDownloadResponse(
        download_url=download_url,
        expires_in_seconds=expires_in,
        filename=document.original_filename,
        content_type=get_content_type(document.format),
    )


@router.post(
    "/{document_id}/process",
    response_model=DocumentProcessResponse,
    status_code=status.HTTP_200_OK,
    summary="Process Document",
    description="Trigger document processing (parsing, chunking, embedding, rule extraction).",
)
async def process_document(
    document_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    background: Annotated[bool, Query(description="Run processing in background")] = False,
) -> DocumentProcessResponse:
    """
    Trigger document processing pipeline.
    
    This endpoint starts the full document processing pipeline:
    1. Parse document (extract text, tables, structure)
    2. Chunk document (semantic chunking with overlap)
    3. Generate embeddings (store in pgvector)
    4. Extract rules (using LLM)
    
    Can be run synchronously (wait for result) or in background.
    """
    # Verify document exists
    result = await db.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()

    if document is None:
        raise NotFoundException(resource="Document", resource_id=str(document_id))

    # Check if already processed
    if document.status in [DocumentStatus.PARSING, DocumentStatus.EXTRACTING]:
        return DocumentProcessResponse(
            document_id=str(document_id),
            success=False,
            status=document.status.value,
            message="Document is already being processed.",
        )

    logger.info(
        "Processing document",
        document_id=str(document_id),
        background=background,
    )

    if background:
        # Use Celery for background processing
        from services.tasks.document_tasks import process_document_task as celery_process_task
        
        task = celery_process_task.delay(str(document_id))
        
        logger.info(
            "Celery task triggered for document processing",
            document_id=str(document_id),
            task_id=task.id,
        )
        
        return DocumentProcessResponse(
            document_id=str(document_id),
            success=True,
            status=document.status.value,
            message=f"Document processing started in background. Task ID: {task.id}. Check document status for progress.",
        )
    else:
        # Run synchronously
        from services.document.processor import get_document_processor
        
        processor = get_document_processor()
        result = await processor.process_document(str(document_id))
        
        return DocumentProcessResponse(
            document_id=result["document_id"],
            success=result["success"],
            status=result["status"],
            chunks_created=result["chunks_created"],
            embeddings_stored=result["embeddings_stored"],
            rules_extracted=result["rules_extracted"],
            error=result["error"],
            message="Document processing completed." if result["success"] else f"Processing failed: {result['error']}",
        )


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Document",
    description="Delete a document and all associated data.",
)
async def delete_document(
    document_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    """
    Delete a document and all associated data (chunks, rules, artifacts).
    This action is irreversible.
    """
    result = await db.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()

    if document is None:
        raise NotFoundException(resource="Document", resource_id=str(document_id))

    # Delete from storage
    try:
        minio_client = get_minio_client()
        minio_client.delete_document(document.storage_path)
    except Exception as e:
        logger.warning(
            "Failed to delete document from storage",
            document_id=str(document_id),
            error=str(e),
        )
        # Continue with database deletion even if storage deletion fails

    # Delete from database (cascades to related tables)
    await db.delete(document)
    await db.commit()

    logger.info("Document deleted successfully", document_id=str(document_id))


@router.get(
    "/{document_id}/status",
    status_code=status.HTTP_200_OK,
    summary="Get document processing status",
    description="Get the current processing status and readiness of a document.",
)
async def get_document_status(
    document_id: Annotated[uuid.UUID, Path(description="Document UUID")],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    """
    Get document processing status including job progress and readiness.
    
    Returns:
        Status information including:
        - document_status: Current document status
        - is_ready: Whether document is ready for querying
        - has_rules: Whether document has extracted rules
        - job_status: Current processing job status (if any)
        - progress: Job progress (0.0 to 1.0)
        - current_step: Current processing step
        - error: Error message if failed
    """
    result = await db.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()

    if document is None:
        raise NotFoundException(resource="Document", resource_id=str(document_id))

    # Get latest processing job
    job_result = await db.execute(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document_id)
        .order_by(ProcessingJob.created_at.desc())
        .limit(1)
    )
    job = job_result.scalar_one_or_none()

    # Check if document has extracted rules
    from database.models import ExtractedRule
    rules_result = await db.execute(
        select(func.count(ExtractedRule.id)).where(ExtractedRule.document_id == document_id)
    )
    rules_count = rules_result.scalar_one() or 0

    # Determine readiness
    is_ready = document.status in [
        DocumentStatus.EXTRACTED,
        DocumentStatus.COMPLETED,
    ]
    has_rules = rules_count > 0

    response = {
        "document_id": str(document_id),
        "document_status": document.status.value,
        "is_ready": is_ready,
        "has_rules": has_rules,
        "rules_count": rules_count,
    }

    if job:
        response.update({
            "job_id": str(job.id),
            "job_status": job.status.value,
            "progress": job.progress,
            "current_step": job.current_step,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        })
        
        if job.error:
            response["error"] = job.error

    logger.debug(
        "Document status retrieved",
        document_id=str(document_id),
        status=document.status.value,
        is_ready=is_ready,
    )

    return response

