"""
DOCX document parser using python-docx.
Extracts structured content including headings, paragraphs, tables, and lists.
"""

import io
import re
from typing import BinaryIO

from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph

from config import get_logger
from services.document.parsers.base import (
    BaseParser,
    DocumentElement,
    ElementType,
    ParsedDocument,
    SourceAnchor,
    TableData,
)

logger = get_logger(__name__)


class DOCXParser(BaseParser):
    """
    DOCX parser using python-docx for structure extraction.
    
    Extracts:
    - Headings (by style name)
    - Paragraphs
    - Tables (with headers and rows)
    - Lists (bulleted and numbered)
    """

    # Heading style patterns
    HEADING_STYLES = [
        "Heading 1",
        "Heading 2",
        "Heading 3",
        "Heading 4",
        "Heading 5",
        "Heading 6",
        "Title",
        "Subtitle",
    ]

    # List style patterns
    LIST_STYLES = [
        "List Bullet",
        "List Number",
        "List Paragraph",
    ]

    def __init__(self, paragraph_min_words: int = 3) -> None:
        """
        Initialize DOCX parser.

        Args:
            paragraph_min_words: Minimum words to consider as paragraph
        """
        self.paragraph_min_words = paragraph_min_words

    def parse(self, content: bytes | BinaryIO) -> ParsedDocument:
        """
        Parse DOCX content and extract structured elements.

        Args:
            content: DOCX content as bytes or file-like object

        Returns:
            ParsedDocument with extracted elements
        """
        if isinstance(content, bytes):
            content = io.BytesIO(content)

        elements: list[DocumentElement] = []
        tables: list[TableData] = []
        all_text_parts: list[str] = []

        try:
            doc = DocxDocument(content)

            paragraph_index = 0
            table_index = 0

            # Process document body
            for element in doc.element.body:
                tag = element.tag.split("}")[-1] if "}" in element.tag else element.tag

                if tag == "p":
                    # Paragraph
                    para = Paragraph(element, doc)
                    para_element = self._process_paragraph(para, paragraph_index)
                    if para_element:
                        elements.append(para_element)
                        all_text_parts.append(para_element.content)
                        if para_element.element_type == ElementType.PARAGRAPH:
                            paragraph_index += 1

                elif tag == "tbl":
                    # Table
                    table = Table(element, doc)
                    table_data = self._process_table(table, table_index)
                    if table_data:
                        tables.append(table_data)
                        table_index += 1

            raw_text = "\n\n".join(all_text_parts)
            word_count = self.count_words(raw_text)

            # Extract metadata
            metadata = self._extract_metadata(doc)

            # Estimate page count based on word count (average ~250-300 words per page)
            # This is an approximation since DOCX doesn't have fixed pages
            estimated_pages = max(1, word_count // 275) if word_count > 0 else 0

            logger.info(
                "DOCX parsed successfully",
                elements=len(elements),
                tables=len(tables),
                words=word_count,
                estimated_pages=estimated_pages,
            )

            return ParsedDocument(
                elements=elements,
                tables=tables,
                metadata=metadata,
                page_count=estimated_pages,
                word_count=word_count,
                raw_text=raw_text,
            )

        except Exception as e:
            logger.exception("DOCX parsing failed", error=str(e))
            raise ValueError(f"Failed to parse DOCX: {str(e)}")

    def _process_paragraph(
        self,
        para: Paragraph,
        paragraph_index: int,
    ) -> DocumentElement | None:
        """Process a paragraph element."""
        text = para.text.strip()
        if not text:
            return None

        style_name = para.style.name if para.style else ""

        # Check if heading
        heading_level = self._get_heading_level(style_name)
        if heading_level:
            return DocumentElement(
                element_type=ElementType.HEADING,
                content=text,
                anchor=SourceAnchor(paragraph_index=paragraph_index),
                level=heading_level,
                metadata={"style": style_name},
            )

        # Check if list item
        if self._is_list_item(para, style_name):
            return DocumentElement(
                element_type=ElementType.LIST_ITEM,
                content=text,
                anchor=SourceAnchor(paragraph_index=paragraph_index),
                metadata={"style": style_name},
            )

        # Regular paragraph
        word_count = self.count_words(text)
        if word_count < self.paragraph_min_words:
            return None

        return DocumentElement(
            element_type=ElementType.PARAGRAPH,
            content=text,
            anchor=SourceAnchor(paragraph_index=paragraph_index),
            metadata={"style": style_name} if style_name else {},
        )

    def _process_table(
        self,
        table: Table,
        table_index: int,
    ) -> TableData | None:
        """Process a table element."""
        if not table.rows:
            return None

        rows_data: list[list[str]] = []
        for row in table.rows:
            row_cells = []
            for cell in row.cells:
                cell_text = cell.text.strip()
                row_cells.append(cell_text)
            rows_data.append(row_cells)

        if not rows_data:
            return None

        # First row as headers
        headers = rows_data[0] if rows_data else []
        data_rows = rows_data[1:] if len(rows_data) > 1 else []

        return TableData(
            headers=headers,
            rows=data_rows,
            anchor=SourceAnchor(table_index=table_index),
        )

    def _get_heading_level(self, style_name: str) -> int | None:
        """Get heading level from style name."""
        if not style_name:
            return None

        style_lower = style_name.lower()

        # Check for Heading N pattern
        match = re.match(r"heading\s*(\d+)", style_lower)
        if match:
            level = int(match.group(1))
            return min(level, 6)  # Cap at 6

        # Special styles
        if style_lower == "title":
            return 1
        if style_lower == "subtitle":
            return 2

        return None

    def _is_list_item(self, para: Paragraph, style_name: str) -> bool:
        """Check if paragraph is a list item."""
        # Check style
        if style_name:
            for list_style in self.LIST_STYLES:
                if list_style.lower() in style_name.lower():
                    return True

        # Check if has numbering
        try:
            if para._element.pPr is not None:
                numPr = para._element.pPr.numPr
                if numPr is not None:
                    return True
        except AttributeError:
            pass

        return False

    def _extract_metadata(self, doc: DocxDocument) -> dict:
        """Extract DOCX metadata."""
        metadata = {}

        try:
            core_props = doc.core_properties
            if core_props.title:
                metadata["title"] = core_props.title
            if core_props.author:
                metadata["author"] = core_props.author
            if core_props.created:
                metadata["created"] = core_props.created.isoformat()
            if core_props.modified:
                metadata["modified"] = core_props.modified.isoformat()
            if core_props.subject:
                metadata["subject"] = core_props.subject
            if core_props.keywords:
                metadata["keywords"] = core_props.keywords
        except Exception as e:
            logger.warning("Failed to extract DOCX metadata", error=str(e))

        return metadata

    def extract_text(self, content: bytes | BinaryIO) -> str:
        """Extract plain text from DOCX."""
        if isinstance(content, bytes):
            content = io.BytesIO(content)

        try:
            doc = DocxDocument(content)
            text_parts = []
            for para in doc.paragraphs:
                if para.text.strip():
                    text_parts.append(para.text)
            return "\n\n".join(text_parts)
        except Exception as e:
            logger.exception("DOCX text extraction failed", error=str(e))
            raise ValueError(f"Failed to extract text from DOCX: {str(e)}")

    def can_parse(self, content: bytes, filename: str | None = None) -> bool:
        """Check if content is a valid DOCX."""
        # Check for ZIP magic bytes (DOCX is a ZIP file)
        if content[:4] == b"PK\x03\x04":
            # Additional check for docx specific content
            if b"word/" in content[:1000] or b"[Content_Types].xml" in content[:1000]:
                return True

        # Check filename extension
        if filename and filename.lower().endswith(".docx"):
            return True

        return False

