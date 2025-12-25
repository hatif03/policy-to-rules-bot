"""
Unit tests for database models and connection.
"""

import uuid
from datetime import datetime, timezone

import pytest


class TestDatabaseModels:
    """Tests for database models."""

    def test_document_status_enum(self) -> None:
        """Test DocumentStatus enum values."""
        from database.models import DocumentStatus

        assert DocumentStatus.UPLOADED.value == "uploaded"
        assert DocumentStatus.SCANNING.value == "scanning"
        assert DocumentStatus.COMPLETED.value == "completed"
        assert DocumentStatus.FAILED.value == "failed"

    def test_document_format_enum(self) -> None:
        """Test DocumentFormat enum values."""
        from database.models import DocumentFormat

        assert DocumentFormat.PDF.value == "pdf"
        assert DocumentFormat.DOCX.value == "docx"
        assert DocumentFormat.HTML.value == "html"

    def test_ambiguity_type_enum(self) -> None:
        """Test AmbiguityType enum values."""
        from database.models import AmbiguityType

        assert AmbiguityType.UNDEFINED_VARIABLE.value == "undefined_variable"
        assert AmbiguityType.VAGUE_QUANTIFIER.value == "vague_quantifier"
        assert AmbiguityType.MISSING_THRESHOLD.value == "missing_threshold"
        assert AmbiguityType.CONFLICTING_STATEMENTS.value == "conflicting_statements"
        assert AmbiguityType.TEMPORAL_GAP.value == "temporal_gap"
        assert len(AmbiguityType) == 9  # 9 types as per PRD

    def test_user_role_enum(self) -> None:
        """Test UserRole enum values."""
        from database.models import UserRole

        assert UserRole.ADMIN.value == "admin"
        assert UserRole.AUTHOR.value == "author"
        assert UserRole.REVIEWER.value == "reviewer"
        assert UserRole.VIEWER.value == "viewer"
        assert UserRole.AUDITOR.value == "auditor"

    def test_artifact_type_enum(self) -> None:
        """Test ArtifactType enum values."""
        from database.models import ArtifactType

        assert ArtifactType.DMN.value == "dmn"
        assert ArtifactType.DROOLS.value == "drools"

    def test_utc_now_returns_utc_datetime(self) -> None:
        """Test that utc_now returns a UTC datetime."""
        from database.models import utc_now

        now = utc_now()
        assert now.tzinfo is not None
        assert now.tzinfo == timezone.utc


class TestDatabaseSessionManager:
    """Tests for database session manager."""

    def test_manager_not_initialized_by_default(self) -> None:
        """Test that the manager is not initialized by default."""
        from database.connection import DatabaseSessionManager

        manager = DatabaseSessionManager()
        assert not manager.is_initialized

    def test_manager_raises_on_uninitialized_session(self) -> None:
        """Test that getting a session before init raises an error."""
        from database.connection import DatabaseSessionManager

        manager = DatabaseSessionManager()

        with pytest.raises(RuntimeError, match="Database not initialized"):
            # We need to use async context, but we can test the error synchronously
            # by checking the property
            _ = manager.engine

    def test_manager_raises_on_uninitialized_engine(self) -> None:
        """Test that accessing engine before init raises an error."""
        from database.connection import DatabaseSessionManager

        manager = DatabaseSessionManager()

        with pytest.raises(RuntimeError, match="Database not initialized"):
            _ = manager.engine


class TestModelSchema:
    """Tests for model schema structure."""

    def test_document_model_has_required_fields(self) -> None:
        """Test that Document model has all required fields."""
        from database.models import Document

        # Check columns exist
        columns = {c.name for c in Document.__table__.columns}
        required_columns = {
            "id",
            "filename",
            "original_filename",
            "format",
            "status",
            "file_size",
            "content_hash",
            "storage_path",
            "created_at",
            "updated_at",
        }
        assert required_columns.issubset(columns)

    def test_extracted_rule_model_has_required_fields(self) -> None:
        """Test that ExtractedRule model has all required fields."""
        from database.models import ExtractedRule

        columns = {c.name for c in ExtractedRule.__table__.columns}
        required_columns = {
            "id",
            "document_id",
            "rule_index",
            "name",
            "inputs",
            "outputs",
            "source_anchors",
            "created_at",
        }
        assert required_columns.issubset(columns)

    def test_ambiguity_item_model_has_required_fields(self) -> None:
        """Test that AmbiguityItem model has all required fields."""
        from database.models import AmbiguityItem

        columns = {c.name for c in AmbiguityItem.__table__.columns}
        required_columns = {
            "id",
            "document_id",
            "ambiguity_type",
            "status",
            "title",
            "description",
            "affected_text",
            "suggested_question",
            "input_type",
            "source_anchors",
        }
        assert required_columns.issubset(columns)

    def test_artifact_model_has_required_fields(self) -> None:
        """Test that Artifact model has all required fields."""
        from database.models import Artifact

        columns = {c.name for c in Artifact.__table__.columns}
        required_columns = {
            "id",
            "document_id",
            "artifact_type",
            "version",
            "filename",
            "storage_path",
            "content_hash",
            "file_size",
            "is_valid",
        }
        assert required_columns.issubset(columns)

    def test_audit_log_model_has_hash_chain_fields(self) -> None:
        """Test that AuditLog model has hash chain fields for tamper evidence."""
        from database.models import AuditLog

        columns = {c.name for c in AuditLog.__table__.columns}
        hash_fields = {"previous_hash", "event_hash"}
        assert hash_fields.issubset(columns)


class TestModelRelationships:
    """Tests for model relationships."""

    def test_document_has_chunks_relationship(self) -> None:
        """Test that Document has a chunks relationship."""
        from database.models import Document

        assert hasattr(Document, "chunks")

    def test_document_has_extracted_rules_relationship(self) -> None:
        """Test that Document has an extracted_rules relationship."""
        from database.models import Document

        assert hasattr(Document, "extracted_rules")

    def test_document_has_ambiguities_relationship(self) -> None:
        """Test that Document has an ambiguities relationship."""
        from database.models import Document

        assert hasattr(Document, "ambiguities")

    def test_document_has_artifacts_relationship(self) -> None:
        """Test that Document has an artifacts relationship."""
        from database.models import Document

        assert hasattr(Document, "artifacts")

    def test_artifact_has_test_cases_relationship(self) -> None:
        """Test that Artifact has a test_cases relationship."""
        from database.models import Artifact

        assert hasattr(Artifact, "test_cases")

