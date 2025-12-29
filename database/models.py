"""
SQLAlchemy ORM models for the Policy-to-Rules Generator.
Defines the database schema for documents, rules, artifacts, and users.
"""

import uuid
from datetime import datetime, timezone
from enum import Enum as PyEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""

    type_annotation_map = {
        dict[str, Any]: JSONB,
        list[dict[str, Any]]: JSONB,
    }


def utc_now() -> datetime:
    """Get current UTC timestamp."""
    return datetime.now(timezone.utc)


# =============================================================================
# Enums
# =============================================================================


class DocumentStatus(str, PyEnum):
    """Status of a document in the processing pipeline."""

    UPLOADED = "uploaded"
    SCANNING = "scanning"
    SCAN_FAILED = "scan_failed"
    PARSING = "parsing"
    PARSED = "parsed"
    EXTRACTING = "extracting"
    EXTRACTED = "extracted"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class DocumentFormat(str, PyEnum):
    """Supported document formats."""

    PDF = "pdf"
    DOCX = "docx"
    HTML = "html"


class AmbiguityType(str, PyEnum):
    """Types of ambiguities that can be detected in policy documents."""

    UNDEFINED_VARIABLE = "undefined_variable"
    VAGUE_QUANTIFIER = "vague_quantifier"
    MISSING_THRESHOLD = "missing_threshold"
    CONFLICTING_STATEMENTS = "conflicting_statements"
    TEMPORAL_GAP = "temporal_gap"
    BROKEN_CROSS_REF = "broken_cross_ref"
    TABLE_TEXT_MISMATCH = "table_text_mismatch"
    UNIT_AMBIGUITY = "unit_ambiguity"
    DATA_LINEAGE_UNKNOWN = "data_lineage_unknown"


class AmbiguityStatus(str, PyEnum):
    """Status of ambiguity resolution."""

    PENDING = "pending"
    RESOLVED = "resolved"
    DEFERRED = "deferred"
    WONT_FIX = "wont_fix"


class ArtifactType(str, PyEnum):
    """Types of generated artifacts."""

    DMN = "dmn"
    DROOLS = "drools"
    BLAZE = "blaze"
    PYTHON = "python"
    JAVA = "java"


class JobStatus(str, PyEnum):
    """Status of a processing job."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TestCaseStatus(str, PyEnum):
    """Status of a test case."""

    ACTIVE = "active"
    DEPRECATED = "deprecated"


class UserRole(str, PyEnum):
    """User roles for RBAC."""

    ADMIN = "admin"
    AUTHOR = "author"
    REVIEWER = "reviewer"
    VIEWER = "viewer"
    AUDITOR = "auditor"


# =============================================================================
# Models
# =============================================================================


class User(Base):
    """User model for authentication and authorization."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole), default=UserRole.VIEWER, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    metadata_: Mapped[dict[str, Any] | None] = mapped_column(
        "metadata", JSONB, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    documents: Mapped[list["Document"]] = relationship(
        "Document", back_populates="uploaded_by_user"
    )

    __table_args__ = (
        Index("ix_users_email", "email"),
        Index("ix_users_external_id", "external_id"),
    )


class Document(Base):
    """Document model for uploaded policy documents."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    format: Mapped[DocumentFormat] = mapped_column(Enum(DocumentFormat), nullable=False)
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus), default=DocumentStatus.UPLOADED, nullable=False
    )
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # SHA-256
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_: Mapped[dict[str, Any] | None] = mapped_column(
        "metadata", JSONB, nullable=True
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    uploaded_by_user: Mapped[User | None] = relationship(
        "User", back_populates="documents"
    )
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        "DocumentChunk", back_populates="document", cascade="all, delete-orphan"
    )
    extracted_rules: Mapped[list["ExtractedRule"]] = relationship(
        "ExtractedRule", back_populates="document", cascade="all, delete-orphan"
    )
    ambiguities: Mapped[list["AmbiguityItem"]] = relationship(
        "AmbiguityItem", back_populates="document", cascade="all, delete-orphan"
    )
    artifacts: Mapped[list["Artifact"]] = relationship(
        "Artifact", back_populates="document", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_documents_status", "status"),
        Index("ix_documents_content_hash", "content_hash"),
        Index("ix_documents_uploaded_by", "uploaded_by"),
        Index("ix_documents_created_at", "created_at"),
    )


class DocumentChunk(Base):
    """Document chunk model for semantic chunking with anchors."""

    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    # Source anchoring
    page_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    paragraph_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    paragraph_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    table_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    anchor_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    # Chunk metadata
    chunk_type: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )  # paragraph, table, list, heading
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    # Relationships
    document: Mapped[Document] = relationship("Document", back_populates="chunks")

    __table_args__ = (
        Index("ix_document_chunks_document_id", "document_id"),
        Index("ix_document_chunks_chunk_index", "document_id", "chunk_index"),
        UniqueConstraint("document_id", "chunk_index", name="uq_document_chunk_index"),
    )


class ExtractedRule(Base):
    """Extracted rule model with inputs, outputs, and calculations."""

    __tablename__ = "extracted_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    rule_index: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Rule components (stored as JSONB for flexibility)
    inputs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    outputs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    calculations: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB, nullable=True
    )
    conditions: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB, nullable=True
    )

    # Source anchoring
    source_anchors: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)

    # Confidence and metadata
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    extraction_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    document: Mapped[Document] = relationship(
        "Document", back_populates="extracted_rules"
    )

    __table_args__ = (
        Index("ix_extracted_rules_document_id", "document_id"),
        UniqueConstraint("document_id", "rule_index", name="uq_document_rule_index"),
    )


class AmbiguityItem(Base):
    """Ambiguity item model for detected ambiguities in policy documents."""

    __tablename__ = "ambiguity_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    ambiguity_type: Mapped[AmbiguityType] = mapped_column(
        Enum(AmbiguityType), nullable=False
    )
    status: Mapped[AmbiguityStatus] = mapped_column(
        Enum(AmbiguityStatus), default=AmbiguityStatus.PENDING, nullable=False
    )

    # Ambiguity details
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    affected_text: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_question: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_choices: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB, nullable=True
    )
    input_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # boolean, numeric, enum, free-text

    # Source anchoring
    source_anchors: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)

    # Resolution
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Metadata
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    metadata_: Mapped[dict[str, Any] | None] = mapped_column(
        "metadata", JSONB, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    document: Mapped[Document] = relationship("Document", back_populates="ambiguities")

    __table_args__ = (
        Index("ix_ambiguity_items_document_id", "document_id"),
        Index("ix_ambiguity_items_status", "status"),
        Index("ix_ambiguity_items_type", "ambiguity_type"),
    )


class Artifact(Base):
    """Generated artifact model for DMN and Drools files."""

    __tablename__ = "artifacts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    artifact_type: Mapped[ArtifactType] = mapped_column(
        Enum(ArtifactType), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)

    # Validation status
    is_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    validation_errors: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB, nullable=True
    )

    # Metadata
    generation_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    # Relationships
    document: Mapped[Document] = relationship("Document", back_populates="artifacts")
    test_cases: Mapped[list["TestCase"]] = relationship(
        "TestCase", back_populates="artifact", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_artifacts_document_id", "document_id"),
        Index("ix_artifacts_type", "artifact_type"),
        UniqueConstraint(
            "document_id", "artifact_type", "version", name="uq_document_artifact_version"
        ),
    )


class ProcessingJob(Base):
    """Processing job model for tracking background document processing tasks."""

    __tablename__ = "processing_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus), default=JobStatus.pending, nullable=False
    )
    
    # Progress tracking
    progress: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # 0.0 to 1.0
    current_step: Mapped[str | None] = mapped_column(String(255), nullable=True)
    
    # Error tracking
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    
    # Timing
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Metadata
    metadata_: Mapped[dict[str, Any] | None] = mapped_column(
        "metadata", JSONB, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    document: Mapped[Document] = relationship("Document")

    __table_args__ = (
        Index("ix_processing_jobs_document_id", "document_id"),
        Index("ix_processing_jobs_status", "status"),
        Index("ix_processing_jobs_created_at", "created_at"),
    )


class TestCase(Base):
    """Test case model for simulation scenarios."""

    __tablename__ = "test_cases"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    artifact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("artifacts.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[TestCaseStatus] = mapped_column(
        Enum(TestCaseStatus), default=TestCaseStatus.ACTIVE, nullable=False
    )

    # Test data
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    expected_outputs: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    tags: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)

    # Source reference
    source_rule_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("extracted_rules.id"), nullable=True
    )
    source_type: Mapped[str] = mapped_column(
        String(50), default="manual", nullable=False
    )  # manual, generated

    # Metadata
    metadata_: Mapped[dict[str, Any] | None] = mapped_column(
        "metadata", JSONB, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    # Relationships
    artifact: Mapped[Artifact] = relationship("Artifact", back_populates="test_cases")

    __table_args__ = (
        Index("ix_test_cases_artifact_id", "artifact_id"),
        Index("ix_test_cases_status", "status"),
    )


class SimulationResult(Base):
    """Simulation result model for test execution results."""

    __tablename__ = "simulation_results"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    test_case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("test_cases.id", ondelete="CASCADE"), nullable=False
    )
    artifact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("artifacts.id", ondelete="CASCADE"), nullable=False
    )

    # Results
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    actual_outputs: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    execution_time_ms: Mapped[float] = mapped_column(Float, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Metadata
    execution_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    executed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    executed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    __table_args__ = (
        Index("ix_simulation_results_test_case_id", "test_case_id"),
        Index("ix_simulation_results_artifact_id", "artifact_id"),
        Index("ix_simulation_results_executed_at", "executed_at"),
    )


class AuditLog(Base):
    """Audit log model for tracking all system events."""

    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )

    # Actor information
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    session_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Event details
    old_value: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    new_value: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    metadata_: Mapped[dict[str, Any] | None] = mapped_column(
        "metadata", JSONB, nullable=True
    )
    correlation_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    outcome: Mapped[str] = mapped_column(
        String(50), default="success", nullable=False
    )  # success, failure, error

    # Timestamps
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    # Hash chain for tamper evidence
    previous_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        Index("ix_audit_logs_event_type", "event_type"),
        Index("ix_audit_logs_action", "action"),
        Index("ix_audit_logs_resource", "resource_type", "resource_id"),
        Index("ix_audit_logs_user_id", "user_id"),
        Index("ix_audit_logs_timestamp", "timestamp"),
        Index("ix_audit_logs_correlation_id", "correlation_id"),
    )

