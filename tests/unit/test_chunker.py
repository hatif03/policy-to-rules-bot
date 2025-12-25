"""
Unit tests for document chunking and anchoring.
"""

import pytest


class TestDocumentChunker:
    """Tests for DocumentChunker."""

    def test_chunker_initialization(self) -> None:
        """Test chunker initialization with defaults."""
        from services.document.chunker import DocumentChunker

        chunker = DocumentChunker()
        assert chunker.chunk_size == 1000
        assert chunker.chunk_overlap == 200
        assert chunker.min_chunk_size == 100

    def test_chunker_custom_settings(self) -> None:
        """Test chunker with custom settings."""
        from services.document.chunker import DocumentChunker

        chunker = DocumentChunker(
            chunk_size=500,
            chunk_overlap=100,
            min_chunk_size=50,
        )
        assert chunker.chunk_size == 500
        assert chunker.chunk_overlap == 100
        assert chunker.min_chunk_size == 50

    def test_estimate_tokens(self) -> None:
        """Test token estimation."""
        from services.document.chunker import DocumentChunker

        chunker = DocumentChunker()
        # Roughly 4 chars per token
        text = "This is a test sentence with some words."
        tokens = chunker._estimate_tokens(text)
        assert tokens > 0
        assert tokens == len(text) // 4


class TestDocumentChunk:
    """Tests for DocumentChunk dataclass."""

    def test_chunk_creation(self) -> None:
        """Test creating a document chunk."""
        from services.document.chunker import DocumentChunk, ChunkAnchor

        anchor = ChunkAnchor(
            chunk_id="test-123",
            page_start=1,
            page_end=1,
        )
        chunk = DocumentChunk(
            content="Test content",
            anchor=anchor,
            chunk_index=0,
            chunk_type="paragraph",
        )
        assert chunk.content == "Test content"
        assert chunk.chunk_index == 0
        assert chunk.chunk_type == "paragraph"

    def test_chunk_content_hash(self) -> None:
        """Test content hash generation."""
        from services.document.chunker import DocumentChunk, ChunkAnchor

        anchor = ChunkAnchor(chunk_id="test-123")
        chunk = DocumentChunk(
            content="Test content",
            anchor=anchor,
            chunk_index=0,
            chunk_type="paragraph",
        )
        
        # Hash should be consistent
        hash1 = chunk.content_hash
        hash2 = chunk.content_hash
        assert hash1 == hash2
        assert len(hash1) == 64  # SHA-256 produces 64 hex chars

    def test_chunk_to_dict(self) -> None:
        """Test chunk serialization."""
        from services.document.chunker import DocumentChunk, ChunkAnchor

        anchor = ChunkAnchor(
            chunk_id="test-123",
            page_start=1,
            element_types=["paragraph"],
        )
        chunk = DocumentChunk(
            content="Test content",
            anchor=anchor,
            chunk_index=0,
            chunk_type="paragraph",
            token_count=25,
        )
        
        data = chunk.to_dict()
        assert data["content"] == "Test content"
        assert data["chunk_index"] == 0
        assert data["chunk_type"] == "paragraph"
        assert data["token_count"] == 25
        assert "content_hash" in data


class TestChunkAnchor:
    """Tests for ChunkAnchor dataclass."""

    def test_anchor_creation(self) -> None:
        """Test creating a chunk anchor."""
        from services.document.chunker import ChunkAnchor

        anchor = ChunkAnchor(
            chunk_id="test-123",
            document_id="doc-456",
            page_start=1,
            page_end=2,
            paragraph_start=0,
            paragraph_end=5,
        )
        assert anchor.chunk_id == "test-123"
        assert anchor.document_id == "doc-456"
        assert anchor.page_start == 1
        assert anchor.page_end == 2

    def test_anchor_to_dict(self) -> None:
        """Test anchor serialization."""
        from services.document.chunker import ChunkAnchor

        anchor = ChunkAnchor(
            chunk_id="test-123",
            page_start=1,
            table_index=2,
            element_types=["table"],
        )
        
        data = anchor.to_dict()
        assert data["chunk_id"] == "test-123"
        assert data["page_start"] == 1
        assert data["table_index"] == 2
        assert data["element_types"] == ["table"]


class TestRuleSourceAnchor:
    """Tests for RuleSourceAnchor."""

    def test_anchor_creation(self) -> None:
        """Test creating a rule source anchor."""
        from services.document.anchor import RuleSourceAnchor

        anchor = RuleSourceAnchor(document_id="doc-123")
        assert anchor.document_id == "doc-123"
        assert len(anchor.chunk_ids) == 0
        assert anchor.confidence == 1.0

    def test_add_chunk(self) -> None:
        """Test adding chunks to anchor."""
        from services.document.anchor import RuleSourceAnchor

        anchor = RuleSourceAnchor(document_id="doc-123")
        anchor.add_chunk(
            chunk_id="chunk-1",
            page=1,
            paragraph=0,
        )
        anchor.add_chunk(
            chunk_id="chunk-2",
            page=2,
            paragraph=1,
        )
        
        assert len(anchor.chunk_ids) == 2
        assert 1 in anchor.pages
        assert 2 in anchor.pages

    def test_format_citation_pages(self) -> None:
        """Test citation formatting with pages."""
        from services.document.anchor import RuleSourceAnchor

        anchor = RuleSourceAnchor(document_id="doc-123")
        anchor.add_chunk(chunk_id="c1", page=1)
        anchor.add_chunk(chunk_id="c2", page=3)
        
        citation = anchor.format_citation()
        assert "Page" in citation or "Pages" in citation

    def test_format_citation_single_page(self) -> None:
        """Test citation formatting with single page."""
        from services.document.anchor import RuleSourceAnchor

        anchor = RuleSourceAnchor(document_id="doc-123")
        anchor.add_chunk(chunk_id="c1", page=5)
        
        citation = anchor.format_citation()
        assert "Page 5" in citation

    def test_to_dict_from_dict(self) -> None:
        """Test serialization roundtrip."""
        from services.document.anchor import RuleSourceAnchor

        anchor = RuleSourceAnchor(
            document_id="doc-123",
            chunk_ids=["c1", "c2"],
            pages=[1, 2],
            confidence=0.9,
        )
        
        data = anchor.to_dict()
        restored = RuleSourceAnchor.from_dict(data)
        
        assert restored.document_id == anchor.document_id
        assert restored.chunk_ids == anchor.chunk_ids
        assert restored.pages == anchor.pages
        assert restored.confidence == anchor.confidence


class TestAnchorManager:
    """Tests for AnchorManager."""

    def test_manager_creation(self) -> None:
        """Test creating an anchor manager."""
        from services.document.anchor import AnchorManager

        manager = AnchorManager(document_id="doc-123")
        assert manager.document_id == "doc-123"

    def test_register_and_retrieve_chunk(self) -> None:
        """Test registering and retrieving chunk info."""
        from services.document.anchor import AnchorManager

        manager = AnchorManager(document_id="doc-123")
        manager.register_chunk(
            chunk_id="chunk-1",
            page_start=1,
            page_end=1,
            paragraph_start=0,
        )
        
        info = manager.get_chunk_info("chunk-1")
        assert info is not None
        assert info["page_start"] == 1

    def test_get_anchor_for_chunks(self) -> None:
        """Test creating anchor from multiple chunks."""
        from services.document.anchor import AnchorManager

        manager = AnchorManager(document_id="doc-123")
        manager.register_chunk(chunk_id="c1", page_start=1)
        manager.register_chunk(chunk_id="c2", page_start=2)
        
        anchor = manager.get_anchor_for_chunks(["c1", "c2"])
        assert anchor.document_id == "doc-123"
        assert "c1" in anchor.chunk_ids
        assert "c2" in anchor.chunk_ids

    def test_get_chunks_by_page(self) -> None:
        """Test getting chunks by page."""
        from services.document.anchor import AnchorManager

        manager = AnchorManager(document_id="doc-123")
        manager.register_chunk(chunk_id="c1", page_start=1)
        manager.register_chunk(chunk_id="c2", page_start=1)
        manager.register_chunk(chunk_id="c3", page_start=2)
        
        page_1_chunks = manager.get_chunks_by_page(1)
        assert len(page_1_chunks) == 2
        assert "c1" in page_1_chunks
        assert "c2" in page_1_chunks

    def test_get_chunks_by_table(self) -> None:
        """Test getting chunks by table index."""
        from services.document.anchor import AnchorManager

        manager = AnchorManager(document_id="doc-123")
        manager.register_chunk(chunk_id="c1", table_index=0)
        manager.register_chunk(chunk_id="c2", page_start=1)
        
        table_chunks = manager.get_chunks_by_table(0)
        assert len(table_chunks) == 1
        assert "c1" in table_chunks


class TestChunkParsedDocument:
    """Tests for chunk_parsed_document convenience function."""

    def test_chunk_simple_document(self) -> None:
        """Test chunking a simple parsed document."""
        from services.document.chunker import chunk_parsed_document
        from services.document.parsers.base import (
            ParsedDocument,
            DocumentElement,
            ElementType,
            SourceAnchor,
        )

        doc = ParsedDocument(
            elements=[
                DocumentElement(
                    element_type=ElementType.HEADING,
                    content="Test Heading",
                    anchor=SourceAnchor(page=1),
                    level=1,
                ),
                DocumentElement(
                    element_type=ElementType.PARAGRAPH,
                    content="This is a test paragraph with enough words to pass the minimum threshold.",
                    anchor=SourceAnchor(page=1, paragraph_index=0),
                ),
            ],
            tables=[],
            page_count=1,
            word_count=20,
        )
        
        chunks = chunk_parsed_document(doc, document_id="test-doc")
        assert len(chunks) > 0
        assert chunks[0].anchor.document_id == "test-doc"

