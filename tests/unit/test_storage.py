"""
Unit tests for MinIO storage client.
"""

import pytest


class TestMinIOClient:
    """Tests for MinIO client."""

    def test_client_not_initialized_by_default(self) -> None:
        """Test that the client is not initialized by default."""
        from services.storage.minio_client import MinIOClient

        client = MinIOClient()
        assert not client.is_initialized

    def test_client_raises_on_uninitialized_access(self) -> None:
        """Test that accessing client before init raises an error."""
        from services.storage.minio_client import MinIOClient

        client = MinIOClient()

        with pytest.raises(RuntimeError, match="MinIO client not initialized"):
            _ = client.client

    def test_get_minio_client_raises_when_not_initialized(self) -> None:
        """Test that get_minio_client raises when not initialized."""
        from services.storage.minio_client import get_minio_client

        # Reset global client for testing
        import services.storage.minio_client as minio_module
        minio_module._minio_client = None

        with pytest.raises(RuntimeError, match="MinIO client not initialized"):
            get_minio_client()


class TestDocumentFormat:
    """Tests for document format detection."""

    def test_pdf_content_type(self) -> None:
        """Test PDF content type detection."""
        from api.routes.documents import get_document_format
        from database.models import DocumentFormat

        result = get_document_format("application/pdf", "test.pdf")
        assert result == DocumentFormat.PDF

    def test_docx_content_type(self) -> None:
        """Test DOCX content type detection."""
        from api.routes.documents import get_document_format
        from database.models import DocumentFormat

        result = get_document_format(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "test.docx"
        )
        assert result == DocumentFormat.DOCX

    def test_html_content_type(self) -> None:
        """Test HTML content type detection."""
        from api.routes.documents import get_document_format
        from database.models import DocumentFormat

        result = get_document_format("text/html", "test.html")
        assert result == DocumentFormat.HTML

    def test_fallback_to_extension(self) -> None:
        """Test fallback to file extension when content type is generic."""
        from api.routes.documents import get_document_format
        from database.models import DocumentFormat

        result = get_document_format("application/octet-stream", "test.pdf")
        assert result == DocumentFormat.PDF

    def test_unsupported_format_raises(self) -> None:
        """Test that unsupported format raises ValidationException."""
        from api.routes.documents import get_document_format
        from api.exceptions import ValidationException

        with pytest.raises(ValidationException):
            get_document_format("application/octet-stream", "test.xyz")


class TestContentType:
    """Tests for content type helpers."""

    def test_get_content_type_pdf(self) -> None:
        """Test content type for PDF."""
        from api.routes.documents import get_content_type
        from database.models import DocumentFormat

        result = get_content_type(DocumentFormat.PDF)
        assert result == "application/pdf"

    def test_get_content_type_docx(self) -> None:
        """Test content type for DOCX."""
        from api.routes.documents import get_content_type
        from database.models import DocumentFormat

        result = get_content_type(DocumentFormat.DOCX)
        assert "wordprocessingml" in result

    def test_get_content_type_html(self) -> None:
        """Test content type for HTML."""
        from api.routes.documents import get_content_type
        from database.models import DocumentFormat

        result = get_content_type(DocumentFormat.HTML)
        assert result == "text/html"


class TestDocumentSchemas:
    """Tests for document Pydantic schemas."""

    def test_document_upload_response_schema(self) -> None:
        """Test DocumentUploadResponse schema."""
        import uuid
        from models.document import DocumentUploadResponse
        from database.models import DocumentFormat, DocumentStatus

        response = DocumentUploadResponse(
            id=uuid.uuid4(),
            filename="test.pdf",
            original_filename="original.pdf",
            format=DocumentFormat.PDF,
            status=DocumentStatus.UPLOADED,
            file_size=1024,
            content_hash="abc123",
            message="Success",
        )

        assert response.filename == "test.pdf"
        assert response.format == DocumentFormat.PDF
        assert response.status == DocumentStatus.UPLOADED

    def test_document_list_response_schema(self) -> None:
        """Test DocumentListResponse schema."""
        from models.document import DocumentListResponse

        response = DocumentListResponse(
            items=[],
            total=0,
            page=1,
            page_size=20,
            pages=0,
        )

        assert response.total == 0
        assert response.page == 1
        assert response.pages == 0

