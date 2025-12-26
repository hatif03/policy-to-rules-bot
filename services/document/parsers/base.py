"""
Base parser interface and common data structures for document parsing.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, BinaryIO


class ElementType(str, Enum):
    """Types of document elements that can be extracted."""

    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST = "list"
    LIST_ITEM = "list_item"
    TABLE = "table"
    TABLE_ROW = "table_row"
    TABLE_CELL = "table_cell"
    IMAGE = "image"
    FOOTER = "footer"
    HEADER = "header"
    PAGE_BREAK = "page_break"
    UNKNOWN = "unknown"


@dataclass
class SourceAnchor:
    """
    Anchor information for tracing elements back to source document.
    Used for rule-to-source linking and citation.
    """

    page: int | None = None
    paragraph_index: int | None = None
    table_index: int | None = None
    row_index: int | None = None
    column_index: int | None = None
    char_start: int | None = None
    char_end: int | None = None
    bbox: tuple[float, float, float, float] | None = None  # x0, y0, x1, y1

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "page": self.page,
            "paragraph_index": self.paragraph_index,
            "table_index": self.table_index,
            "row_index": self.row_index,
            "column_index": self.column_index,
            "char_start": self.char_start,
            "char_end": self.char_end,
            "bbox": self.bbox,
        }


@dataclass
class DocumentElement:
    """
    A single element extracted from a document.
    Can be a heading, paragraph, table, list, etc.
    """

    element_type: ElementType
    content: str
    anchor: SourceAnchor
    level: int | None = None  # For headings (1-6)
    metadata: dict[str, Any] = field(default_factory=dict)
    children: list["DocumentElement"] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "element_type": self.element_type.value,
            "content": self.content,
            "anchor": self.anchor.to_dict(),
            "level": self.level,
            "metadata": self.metadata,
            "children": [child.to_dict() for child in self.children],
        }


@dataclass
class TableData:
    """Structured representation of a table."""

    headers: list[str]
    rows: list[list[str]]
    anchor: SourceAnchor
    caption: str | None = None

    @property
    def row_count(self) -> int:
        """Number of rows excluding header."""
        return len(self.rows)

    @property
    def column_count(self) -> int:
        """Number of columns."""
        return len(self.headers) if self.headers else (len(self.rows[0]) if self.rows else 0)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "headers": self.headers,
            "rows": self.rows,
            "anchor": self.anchor.to_dict(),
            "caption": self.caption,
            "row_count": self.row_count,
            "column_count": self.column_count,
        }


@dataclass
class Footnote:
    """A footnote reference and content."""

    reference: str  # e.g., "1", "*", "[1]"
    content: str  # Footnote text
    anchor: "SourceAnchor"  # Location in document


@dataclass
class CrossReference:
    """A cross-reference to another part of the document."""

    text: str  # Reference text (e.g., "see Section 2.1")
    target: str | None  # Target section/chapter/page if identified
    anchor: "SourceAnchor"  # Location in document


@dataclass
class ParsedDocument:
    """
    Result of parsing a document.
    Contains structured elements and metadata.
    """

    elements: list[DocumentElement]
    tables: list[TableData]
    metadata: dict[str, Any] = field(default_factory=dict)
    footnotes: list["Footnote"] = field(default_factory=list)
    cross_references: list["CrossReference"] = field(default_factory=list)
    page_count: int = 0
    word_count: int = 0
    raw_text: str = ""

    def get_headings(self) -> list[DocumentElement]:
        """Get all heading elements."""
        return [e for e in self.elements if e.element_type == ElementType.HEADING]

    def get_paragraphs(self) -> list[DocumentElement]:
        """Get all paragraph elements."""
        return [e for e in self.elements if e.element_type == ElementType.PARAGRAPH]

    def get_lists(self) -> list[DocumentElement]:
        """Get all list elements."""
        return [e for e in self.elements if e.element_type == ElementType.LIST]

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "elements": [e.to_dict() for e in self.elements],
            "tables": [t.to_dict() for t in self.tables],
            "metadata": self.metadata,
            "page_count": self.page_count,
            "word_count": self.word_count,
        }


class BaseParser(ABC):
    """
    Abstract base class for document parsers.
    All format-specific parsers should inherit from this class.
    """

    @abstractmethod
    def parse(self, content: bytes | BinaryIO) -> ParsedDocument:
        """
        Parse document content and extract structured elements.

        Args:
            content: Document content as bytes or file-like object

        Returns:
            ParsedDocument with extracted elements
        """
        pass

    @abstractmethod
    def extract_text(self, content: bytes | BinaryIO) -> str:
        """
        Extract plain text from document.

        Args:
            content: Document content as bytes or file-like object

        Returns:
            Plain text content
        """
        pass

    @abstractmethod
    def can_parse(self, content: bytes, filename: str | None = None) -> bool:
        """
        Check if this parser can handle the given content.

        Args:
            content: Document content as bytes
            filename: Optional filename for format detection

        Returns:
            True if this parser can handle the content
        """
        pass

    @staticmethod
    def count_words(text: str) -> int:
        """Count words in text."""
        return len(text.split())

