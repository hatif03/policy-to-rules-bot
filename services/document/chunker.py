"""
Document chunking service for semantic chunking with source anchoring.
Supports layout-aware chunking that preserves tables and list context.
"""

import hashlib
import uuid
from dataclasses import dataclass, field
from typing import Any

from langchain.text_splitter import RecursiveCharacterTextSplitter

from config import get_logger
from services.document.parsers.base import (
    DocumentElement,
    ElementType,
    ParsedDocument,
    SourceAnchor,
    TableData,
)

logger = get_logger(__name__)


@dataclass
class ChunkAnchor:
    """
    Enhanced anchor information for document chunks.
    Provides detailed source location for rule-to-document linking.
    """

    chunk_id: str
    document_id: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    paragraph_start: int | None = None
    paragraph_end: int | None = None
    table_index: int | None = None
    element_types: list[str] = field(default_factory=list)
    source_text_hash: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "page_start": self.page_start,
            "page_end": self.page_end,
            "paragraph_start": self.paragraph_start,
            "paragraph_end": self.paragraph_end,
            "table_index": self.table_index,
            "element_types": self.element_types,
            "source_text_hash": self.source_text_hash,
        }


@dataclass
class DocumentChunk:
    """
    A chunk of document content with full anchor information.
    """

    content: str
    anchor: ChunkAnchor
    chunk_index: int
    chunk_type: str  # paragraph, table, list, mixed
    token_count: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def content_hash(self) -> str:
        """Generate SHA-256 hash of content."""
        return hashlib.sha256(self.content.encode()).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "content": self.content,
            "anchor": self.anchor.to_dict(),
            "chunk_index": self.chunk_index,
            "chunk_type": self.chunk_type,
            "token_count": self.token_count,
            "content_hash": self.content_hash,
            "metadata": self.metadata,
        }


class DocumentChunker:
    """
    Semantic document chunker with layout awareness.
    
    Features:
    - Preserves document structure (tables, lists stay intact)
    - Maintains heading hierarchy context
    - Creates detailed source anchors for each chunk
    - Supports configurable chunk sizes with overlap
    """

    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        min_chunk_size: int = 100,
        separators: list[str] | None = None,
    ) -> None:
        """
        Initialize the document chunker.

        Args:
            chunk_size: Target size for each chunk in characters
            chunk_overlap: Overlap between chunks in characters
            min_chunk_size: Minimum chunk size (smaller chunks are merged)
            separators: Custom separators for splitting
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size

        # Default separators optimized for policy documents
        self.separators = separators or [
            "\n\n\n",  # Multiple blank lines (section breaks)
            "\n\n",    # Paragraph breaks
            "\n",      # Line breaks
            ". ",      # Sentences
            ", ",      # Clauses
            " ",       # Words
            "",        # Characters (last resort)
        ]

        self._text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=self.separators,
            length_function=len,
        )

    def chunk_document(
        self,
        document: ParsedDocument,
        document_id: str | None = None,
    ) -> list[DocumentChunk]:
        """
        Chunk a parsed document with layout awareness.

        Args:
            document: ParsedDocument from parser
            document_id: Optional document ID for anchoring

        Returns:
            List of DocumentChunk objects
        """
        chunks: list[DocumentChunk] = []
        chunk_index = 0

        # Track current context
        current_heading: str | None = None
        current_page: int | None = None

        # Group elements into logical sections
        sections = self._group_into_sections(document.elements)

        for section in sections:
            # Update context from section
            if section["heading"]:
                current_heading = section["heading"]

            section_elements = section["elements"]
            if not section_elements:
                continue

            # Check if section contains a table
            has_table = any(
                e.element_type == ElementType.TABLE for e in section_elements
            )

            if has_table:
                # Process tables separately to keep them intact
                for element in section_elements:
                    if element.element_type == ElementType.TABLE:
                        # Find corresponding table data
                        table_data = self._find_table_for_element(
                            element, document.tables
                        )
                        if table_data:
                            table_chunk = self._create_table_chunk(
                                table_data,
                                chunk_index,
                                document_id,
                                current_heading,
                            )
                            chunks.append(table_chunk)
                            chunk_index += 1
                    else:
                        # Regular element in table section
                        element_chunks = self._chunk_element(
                            element,
                            chunk_index,
                            document_id,
                            current_heading,
                        )
                        for ec in element_chunks:
                            chunks.append(ec)
                            chunk_index += 1
            else:
                # Group non-table elements and chunk together
                section_text = self._combine_section_text(section_elements)
                if section_text:
                    section_chunks = self._chunk_text(
                        section_text,
                        chunk_index,
                        document_id,
                        section_elements,
                        current_heading,
                    )
                    for sc in section_chunks:
                        chunks.append(sc)
                        chunk_index += 1

        # Also process tables that might not be in elements
        for table_idx, table in enumerate(document.tables):
            # Check if already processed
            existing = any(
                c.anchor.table_index == table_idx for c in chunks
            )
            if not existing:
                table_chunk = self._create_table_chunk(
                    table,
                    chunk_index,
                    document_id,
                    None,
                )
                chunks.append(table_chunk)
                chunk_index += 1

        logger.info(
            "Document chunked",
            total_chunks=len(chunks),
            document_id=document_id,
        )

        return chunks

    def _group_into_sections(
        self,
        elements: list[DocumentElement],
    ) -> list[dict[str, Any]]:
        """Group elements into sections based on headings."""
        sections: list[dict[str, Any]] = []
        current_section: dict[str, Any] = {
            "heading": None,
            "heading_level": None,
            "elements": [],
        }

        for element in elements:
            if element.element_type == ElementType.HEADING:
                # Start new section
                if current_section["elements"]:
                    sections.append(current_section)
                current_section = {
                    "heading": element.content,
                    "heading_level": element.level,
                    "elements": [element],
                }
            elif element.element_type == ElementType.PAGE_BREAK:
                # Don't break sections on page breaks, just skip
                continue
            else:
                current_section["elements"].append(element)

        # Add last section
        if current_section["elements"]:
            sections.append(current_section)

        return sections

    def _combine_section_text(self, elements: list[DocumentElement]) -> str:
        """Combine elements into a single text."""
        parts = []
        for element in elements:
            if element.element_type == ElementType.HEADING:
                parts.append(f"\n\n{element.content}\n")
            elif element.element_type == ElementType.LIST_ITEM:
                parts.append(f"• {element.content}")
            elif element.element_type == ElementType.PARAGRAPH:
                parts.append(element.content)

        return "\n".join(parts)

    def _chunk_text(
        self,
        text: str,
        start_index: int,
        document_id: str | None,
        source_elements: list[DocumentElement],
        heading_context: str | None,
    ) -> list[DocumentChunk]:
        """Chunk a text block using the text splitter."""
        if len(text) <= self.min_chunk_size:
            # Don't split small texts
            return [
                self._create_chunk(
                    text,
                    start_index,
                    document_id,
                    source_elements,
                    heading_context,
                    "paragraph",
                )
            ]

        # Use LangChain splitter
        text_chunks = self._text_splitter.split_text(text)

        chunks = []
        for i, chunk_text in enumerate(text_chunks):
            chunk = self._create_chunk(
                chunk_text,
                start_index + i,
                document_id,
                source_elements,
                heading_context,
                "mixed" if len(text_chunks) > 1 else "paragraph",
            )
            chunks.append(chunk)

        return chunks

    def _create_chunk(
        self,
        content: str,
        chunk_index: int,
        document_id: str | None,
        source_elements: list[DocumentElement],
        heading_context: str | None,
        chunk_type: str,
    ) -> DocumentChunk:
        """Create a DocumentChunk with anchor information."""
        # Extract anchor info from source elements
        pages = set()
        paragraphs = []
        element_types = set()

        for element in source_elements:
            element_types.add(element.element_type.value)
            if element.anchor.page:
                pages.add(element.anchor.page)
            if element.anchor.paragraph_index is not None:
                paragraphs.append(element.anchor.paragraph_index)

        anchor = ChunkAnchor(
            chunk_id=str(uuid.uuid4()),
            document_id=document_id,
            page_start=min(pages) if pages else None,
            page_end=max(pages) if pages else None,
            paragraph_start=min(paragraphs) if paragraphs else None,
            paragraph_end=max(paragraphs) if paragraphs else None,
            element_types=list(element_types),
            source_text_hash=hashlib.sha256(content.encode()).hexdigest()[:16],
        )

        metadata = {}
        if heading_context:
            metadata["heading_context"] = heading_context

        return DocumentChunk(
            content=content,
            anchor=anchor,
            chunk_index=chunk_index,
            chunk_type=chunk_type,
            token_count=self._estimate_tokens(content),
            metadata=metadata,
        )

    def _create_table_chunk(
        self,
        table: TableData,
        chunk_index: int,
        document_id: str | None,
        heading_context: str | None,
    ) -> DocumentChunk:
        """Create a chunk from a table, keeping it intact."""
        # Convert table to text representation
        lines = []
        if table.caption:
            lines.append(f"Table: {table.caption}")

        # Headers
        if table.headers:
            lines.append(" | ".join(table.headers))
            lines.append("-" * 40)

        # Rows
        for row in table.rows:
            lines.append(" | ".join(row))

        content = "\n".join(lines)

        anchor = ChunkAnchor(
            chunk_id=str(uuid.uuid4()),
            document_id=document_id,
            page_start=table.anchor.page,
            page_end=table.anchor.page,
            table_index=table.anchor.table_index,
            element_types=["table"],
            source_text_hash=hashlib.sha256(content.encode()).hexdigest()[:16],
        )

        metadata = {"row_count": table.row_count, "column_count": table.column_count}
        if heading_context:
            metadata["heading_context"] = heading_context

        return DocumentChunk(
            content=content,
            anchor=anchor,
            chunk_index=chunk_index,
            chunk_type="table",
            token_count=self._estimate_tokens(content),
            metadata=metadata,
        )

    def _chunk_element(
        self,
        element: DocumentElement,
        chunk_index: int,
        document_id: str | None,
        heading_context: str | None,
    ) -> list[DocumentChunk]:
        """Chunk a single element."""
        return self._chunk_text(
            element.content,
            chunk_index,
            document_id,
            [element],
            heading_context,
        )

    def _find_table_for_element(
        self,
        element: DocumentElement,
        tables: list[TableData],
    ) -> TableData | None:
        """Find the table data corresponding to a table element."""
        if element.anchor.table_index is not None:
            for table in tables:
                if table.anchor.table_index == element.anchor.table_index:
                    return table
        return None

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count (roughly 4 chars per token for English)."""
        return len(text) // 4


# Convenience function
def chunk_parsed_document(
    document: ParsedDocument,
    document_id: str | None = None,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[DocumentChunk]:
    """
    Convenience function to chunk a parsed document.

    Args:
        document: ParsedDocument from parser
        document_id: Optional document ID
        chunk_size: Target chunk size in characters
        chunk_overlap: Overlap between chunks

    Returns:
        List of DocumentChunk objects
    """
    chunker = DocumentChunker(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return chunker.chunk_document(document, document_id)

