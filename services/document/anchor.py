"""
Source anchoring utilities for linking rules back to document sources.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RuleSourceAnchor:
    """
    Anchor linking an extracted rule to its source location(s) in documents.
    Supports multiple source locations for rules derived from multiple passages.
    """

    document_id: str
    chunk_ids: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)
    paragraphs: list[int] = field(default_factory=list)
    tables: list[int] = field(default_factory=list)
    source_quotes: list[str] = field(default_factory=list)
    confidence: float = 1.0

    def add_chunk(
        self,
        chunk_id: str,
        page: int | None = None,
        paragraph: int | None = None,
        table: int | None = None,
        source_quote: str | None = None,
    ) -> None:
        """Add a source chunk to this anchor."""
        if chunk_id not in self.chunk_ids:
            self.chunk_ids.append(chunk_id)
        if page is not None and page not in self.pages:
            self.pages.append(page)
        if paragraph is not None and paragraph not in self.paragraphs:
            self.paragraphs.append(paragraph)
        if table is not None and table not in self.tables:
            self.tables.append(table)
        if source_quote and source_quote not in self.source_quotes:
            self.source_quotes.append(source_quote)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "document_id": self.document_id,
            "chunk_ids": self.chunk_ids,
            "pages": self.pages,
            "paragraphs": self.paragraphs,
            "tables": self.tables,
            "source_quotes": self.source_quotes,
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RuleSourceAnchor":
        """Create from dictionary."""
        return cls(
            document_id=data["document_id"],
            chunk_ids=data.get("chunk_ids", []),
            pages=data.get("pages", []),
            paragraphs=data.get("paragraphs", []),
            tables=data.get("tables", []),
            source_quotes=data.get("source_quotes", []),
            confidence=data.get("confidence", 1.0),
        )

    def format_citation(self) -> str:
        """Format a human-readable citation string."""
        parts = []

        if self.pages:
            if len(self.pages) == 1:
                parts.append(f"Page {self.pages[0]}")
            else:
                parts.append(f"Pages {min(self.pages)}-{max(self.pages)}")

        if self.paragraphs:
            if len(self.paragraphs) == 1:
                parts.append(f"¶{self.paragraphs[0]}")
            else:
                parts.append(f"¶{min(self.paragraphs)}-{max(self.paragraphs)}")

        if self.tables:
            table_refs = [f"Table {t}" for t in self.tables]
            parts.append(", ".join(table_refs))

        return ", ".join(parts) if parts else "Source unspecified"


@dataclass
class AnchorManager:
    """
    Manages source anchors across a document processing session.
    Tracks chunk-to-anchor mappings for efficient retrieval.
    """

    document_id: str
    _chunk_anchors: dict[str, dict[str, Any]] = field(default_factory=dict)

    def register_chunk(
        self,
        chunk_id: str,
        page_start: int | None = None,
        page_end: int | None = None,
        paragraph_start: int | None = None,
        paragraph_end: int | None = None,
        table_index: int | None = None,
        content_preview: str | None = None,
    ) -> None:
        """Register a chunk with its anchor information."""
        self._chunk_anchors[chunk_id] = {
            "page_start": page_start,
            "page_end": page_end,
            "paragraph_start": paragraph_start,
            "paragraph_end": paragraph_end,
            "table_index": table_index,
            "content_preview": content_preview[:100] if content_preview else None,
        }

    def get_anchor_for_chunks(
        self,
        chunk_ids: list[str],
        confidence: float = 1.0,
    ) -> RuleSourceAnchor:
        """Create a RuleSourceAnchor from multiple chunks."""
        anchor = RuleSourceAnchor(
            document_id=self.document_id,
            confidence=confidence,
        )

        for chunk_id in chunk_ids:
            if chunk_id in self._chunk_anchors:
                chunk_info = self._chunk_anchors[chunk_id]
                anchor.add_chunk(
                    chunk_id=chunk_id,
                    page=chunk_info.get("page_start"),
                    paragraph=chunk_info.get("paragraph_start"),
                    table=chunk_info.get("table_index"),
                    source_quote=chunk_info.get("content_preview"),
                )

        return anchor

    def get_chunk_info(self, chunk_id: str) -> dict[str, Any] | None:
        """Get anchor information for a specific chunk."""
        return self._chunk_anchors.get(chunk_id)

    def get_all_chunks(self) -> dict[str, dict[str, Any]]:
        """Get all registered chunks."""
        return self._chunk_anchors.copy()

    def get_chunks_by_page(self, page: int) -> list[str]:
        """Get all chunk IDs on a specific page."""
        return [
            chunk_id
            for chunk_id, info in self._chunk_anchors.items()
            if info.get("page_start") == page or info.get("page_end") == page
        ]

    def get_chunks_by_table(self, table_index: int) -> list[str]:
        """Get all chunk IDs for a specific table."""
        return [
            chunk_id
            for chunk_id, info in self._chunk_anchors.items()
            if info.get("table_index") == table_index
        ]

