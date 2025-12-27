"""
PDF document parser using pdfplumber.
Extracts structured content including headings, paragraphs, tables, and lists.
"""

import io
import re
from typing import BinaryIO

import pdfplumber

from config import get_logger
from services.document.parsers.base import (
    BaseParser,
    CrossReference,
    DocumentElement,
    ElementType,
    Footnote,
    ParsedDocument,
    SourceAnchor,
    TableData,
)

logger = get_logger(__name__)


class PDFParser(BaseParser):
    """
    PDF parser using pdfplumber for structure extraction.
    
    Extracts:
    - Headings (detected by font size/style)
    - Paragraphs
    - Tables (with headers and rows)
    - Lists (bulleted and numbered)
    """

    # Common heading patterns
    HEADING_PATTERNS = [
        r"^(?:CHAPTER|SECTION|ARTICLE|PART)\s+\d+",  # CHAPTER 1, SECTION 2, etc.
        r"^\d+\.(?:\d+\.)*\s+[A-Z]",  # 1. Title, 1.1. Subtitle
        r"^[IVXLCDM]+\.\s+",  # Roman numerals
        r"^[A-Z][A-Z\s]+$",  # ALL CAPS
    ]

    # List item patterns
    LIST_ITEM_PATTERNS = [
        r"^[\•\-\*\→\►]\s+",  # Bullet points
        r"^\d+[\.\)]\s+",  # Numbered lists: 1. or 1)
        r"^[a-z][\.\)]\s+",  # Lettered lists: a. or a)
        r"^[ivxlcdm]+[\.\)]\s+",  # Roman numeral lists
    ]

    def __init__(
        self,
        heading_min_size: float = 12.0,
        paragraph_min_words: int = 3,
    ) -> None:
        """
        Initialize PDF parser.

        Args:
            heading_min_size: Minimum font size to consider as heading
            paragraph_min_words: Minimum words to consider as paragraph
        """
        self.heading_min_size = heading_min_size
        self.paragraph_min_words = paragraph_min_words

    def parse(self, content: bytes | BinaryIO) -> ParsedDocument:
        """
        Parse PDF content and extract structured elements.

        Args:
            content: PDF content as bytes or file-like object

        Returns:
            ParsedDocument with extracted elements
        """
        if isinstance(content, bytes):
            content = io.BytesIO(content)

        elements: list[DocumentElement] = []
        tables: list[TableData] = []
        all_text_parts: list[str] = []
        page_count = 0

        try:
            with pdfplumber.open(content) as pdf:
                page_count = len(pdf.pages)
                paragraph_index = 0
                table_index = 0

                for page_num, page in enumerate(pdf.pages):
                    page_number = page_num + 1

                    # Extract tables first
                    page_tables = self._extract_tables(page, page_number, table_index)
                    tables.extend(page_tables)
                    table_index += len(page_tables)

                    # Get table bounding boxes to exclude from text extraction
                    table_bboxes = [
                        t.anchor.bbox for t in page_tables if t.anchor.bbox
                    ]

                    # Extract text elements
                    page_elements, page_text, paragraph_index = self._extract_text_elements(
                        page, page_number, paragraph_index, table_bboxes
                    )
                    elements.extend(page_elements)
                    all_text_parts.append(page_text)

                    # Add page break marker (except for last page)
                    if page_num < len(pdf.pages) - 1:
                        elements.append(
                            DocumentElement(
                                element_type=ElementType.PAGE_BREAK,
                                content="",
                                anchor=SourceAnchor(page=page_number),
                            )
                        )

            raw_text = "\n\n".join(all_text_parts)
            word_count = self.count_words(raw_text)

            # Extract metadata from PDF info
            content.seek(0)
            with pdfplumber.open(content) as pdf:
                metadata = self._extract_metadata(pdf)

            logger.info(
                "PDF parsed successfully",
                pages=page_count,
                elements=len(elements),
                tables=len(tables),
                words=word_count,
            )

            # Extract footnotes and cross-references
            content.seek(0)
            with pdfplumber.open(content) as pdf:
                footnotes = self._extract_footnotes(pdf, elements)
            cross_references = self._extract_cross_references(elements)

            return ParsedDocument(
                elements=elements,
                tables=tables,
                metadata=metadata,
                page_count=page_count,
                word_count=word_count,
                raw_text=raw_text,
                footnotes=footnotes,
                cross_references=cross_references,
            )

        except Exception as e:
            logger.exception("PDF parsing failed", error=str(e))
            raise ValueError(f"Failed to parse PDF: {str(e)}")

    def _extract_tables(
        self,
        page: pdfplumber.page.Page,
        page_number: int,
        start_index: int,
    ) -> list[TableData]:
        """Extract tables from a page."""
        tables: list[TableData] = []

        try:
            page_tables = page.extract_tables()

            for idx, table_data in enumerate(page_tables):
                if not table_data or len(table_data) < 2:
                    continue

                # First row as headers
                headers = [str(cell).strip() if cell else "" for cell in table_data[0]]
                rows = [
                    [str(cell).strip() if cell else "" for cell in row]
                    for row in table_data[1:]
                ]

                # Get table bounding box
                table_bbox = None
                if page.find_tables():
                    try:
                        table_obj = page.find_tables()[idx]
                        table_bbox = table_obj.bbox
                    except (IndexError, AttributeError):
                        pass

                table = TableData(
                    headers=headers,
                    rows=rows,
                    anchor=SourceAnchor(
                        page=page_number,
                        table_index=start_index + idx,
                        bbox=table_bbox,
                    ),
                )
                tables.append(table)

        except Exception as e:
            logger.warning(
                "Table extraction failed on page",
                page=page_number,
                error=str(e),
            )

        return tables

    def _extract_text_elements(
        self,
        page: pdfplumber.page.Page,
        page_number: int,
        start_paragraph_index: int,
        exclude_bboxes: list[tuple],
    ) -> tuple[list[DocumentElement], str, int]:
        """
        Extract text elements from a page.

        Returns:
            Tuple of (elements, raw_text, next_paragraph_index)
        """
        elements: list[DocumentElement] = []
        paragraph_index = start_paragraph_index

        # Extract text with character-level info for font analysis
        chars = page.chars

        # Get full page text
        text = page.extract_text() or ""
        if not text.strip():
            return elements, "", paragraph_index

        # Split into lines and analyze
        lines = text.split("\n")
        current_paragraph: list[str] = []
        char_offset = 0

        for line in lines:
            line = line.strip()
            if not line:
                # End of paragraph
                if current_paragraph:
                    para_text = " ".join(current_paragraph)
                    element = self._create_text_element(
                        para_text,
                        page_number,
                        paragraph_index,
                        chars,
                        char_offset,
                    )
                    if element:
                        elements.append(element)
                        if element.element_type == ElementType.PARAGRAPH:
                            paragraph_index += 1
                    current_paragraph = []
                continue

            # Check if line is in a table bounding box (skip)
            # This is a simplified check - could be improved with char positions

            # Check if this is a list item
            if self._is_list_item(line):
                # Flush current paragraph
                if current_paragraph:
                    para_text = " ".join(current_paragraph)
                    element = self._create_text_element(
                        para_text,
                        page_number,
                        paragraph_index,
                        chars,
                        char_offset,
                    )
                    if element:
                        elements.append(element)
                        if element.element_type == ElementType.PARAGRAPH:
                            paragraph_index += 1
                    current_paragraph = []

                # Add list item
                elements.append(
                    DocumentElement(
                        element_type=ElementType.LIST_ITEM,
                        content=line,
                        anchor=SourceAnchor(
                            page=page_number,
                            paragraph_index=paragraph_index,
                        ),
                    )
                )
                continue

            # Check if this looks like a heading
            if self._is_heading(line, chars, char_offset):
                # Flush current paragraph
                if current_paragraph:
                    para_text = " ".join(current_paragraph)
                    element = self._create_text_element(
                        para_text,
                        page_number,
                        paragraph_index,
                        chars,
                        char_offset,
                    )
                    if element:
                        elements.append(element)
                        if element.element_type == ElementType.PARAGRAPH:
                            paragraph_index += 1
                    current_paragraph = []

                # Add heading
                level = self._detect_heading_level(line, chars, char_offset)
                elements.append(
                    DocumentElement(
                        element_type=ElementType.HEADING,
                        content=line,
                        anchor=SourceAnchor(
                            page=page_number,
                            paragraph_index=paragraph_index,
                        ),
                        level=level,
                    )
                )
                continue

            # Add to current paragraph
            current_paragraph.append(line)
            char_offset += len(line) + 1

        # Flush remaining paragraph
        if current_paragraph:
            para_text = " ".join(current_paragraph)
            element = self._create_text_element(
                para_text,
                page_number,
                paragraph_index,
                chars,
                char_offset,
            )
            if element:
                elements.append(element)
                if element.element_type == ElementType.PARAGRAPH:
                    paragraph_index += 1

        return elements, text, paragraph_index

    def _create_text_element(
        self,
        text: str,
        page_number: int,
        paragraph_index: int,
        chars: list,
        char_offset: int,
    ) -> DocumentElement | None:
        """Create a text element (paragraph or heading)."""
        if not text.strip():
            return None

        word_count = self.count_words(text)
        if word_count < self.paragraph_min_words:
            return None

        return DocumentElement(
            element_type=ElementType.PARAGRAPH,
            content=text,
            anchor=SourceAnchor(
                page=page_number,
                paragraph_index=paragraph_index,
                char_start=char_offset,
                char_end=char_offset + len(text),
            ),
        )

    def _is_heading(self, text: str, chars: list, char_offset: int) -> bool:
        """Detect if text is a heading based on patterns and font."""
        # Check heading patterns
        for pattern in self.HEADING_PATTERNS:
            if re.match(pattern, text, re.IGNORECASE):
                return True

        # Short lines that end with colon often are headers
        if len(text) < 100 and text.endswith(":"):
            return True

        # Check font size (if we have character info)
        # This is simplified - full implementation would check actual char positions
        if chars and len(text) < 150:
            # Get average font size for first few chars
            try:
                sample_chars = [c for c in chars[:10] if c.get("size")]
                if sample_chars:
                    avg_size = sum(c["size"] for c in sample_chars) / len(sample_chars)
                    if avg_size >= self.heading_min_size:
                        return True
            except (KeyError, TypeError):
                pass

        return False

    def _detect_heading_level(self, text: str, chars: list, char_offset: int) -> int:
        """Detect heading level (1-6) based on patterns and font size."""
        # Check for numbered patterns
        if re.match(r"^(?:CHAPTER|PART)\s+", text, re.IGNORECASE):
            return 1
        if re.match(r"^(?:SECTION|ARTICLE)\s+", text, re.IGNORECASE):
            return 2
        if re.match(r"^\d+\.\s+", text):
            return 2
        if re.match(r"^\d+\.\d+\.\s+", text):
            return 3
        if re.match(r"^\d+\.\d+\.\d+\.\s+", text):
            return 4

        # Default to level 2
        return 2

    def _is_list_item(self, text: str) -> bool:
        """Check if text is a list item."""
        for pattern in self.LIST_ITEM_PATTERNS:
            if re.match(pattern, text):
                return True
        return False

    def _extract_metadata(self, pdf: pdfplumber.PDF) -> dict:
        """Extract PDF metadata."""
        metadata = {}

        try:
            if pdf.metadata:
                for key, value in pdf.metadata.items():
                    if value:
                        # Clean up common metadata keys
                        clean_key = key.replace("/", "").lower()
                        metadata[clean_key] = str(value)
        except Exception as e:
            logger.warning("Failed to extract PDF metadata", error=str(e))

        return metadata

    def extract_text(self, content: bytes | BinaryIO) -> str:
        """Extract plain text from PDF."""
        if isinstance(content, bytes):
            content = io.BytesIO(content)

        text_parts = []
        try:
            with pdfplumber.open(content) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)
        except Exception as e:
            logger.exception("PDF text extraction failed", error=str(e))
            raise ValueError(f"Failed to extract text from PDF: {str(e)}")

        return "\n\n".join(text_parts)

    def _extract_footnotes(
        self,
        pdf: pdfplumber.PDF,
        elements: list[DocumentElement],
    ) -> list[Footnote]:
        """
        Extract footnotes from PDF.
        
        This is a simplified implementation. Full implementation would:
        - Detect footnote markers in text (superscript numbers, asterisks, etc.)
        - Find corresponding footnote text at bottom of pages
        - Link them together
        
        For now, returns empty list as footnotes are not critical for rule extraction.
        """
        footnotes: list[Footnote] = []
        
        # TODO: Implement full footnote extraction
        # This would involve:
        # 1. Scanning text for footnote markers (e.g., "text¹", "text*", "text[1]")
        # 2. Finding footnote text at page bottoms
        # 3. Creating Footnote objects with references
        
        return footnotes

    def _extract_cross_references(
        self,
        elements: list[DocumentElement],
    ) -> list[CrossReference]:
        """
        Extract cross-references from document elements.
        
        Detects patterns like:
        - "see Section 2.1"
        - "refer to Chapter 3"
        - "as shown in Table 1"
        """
        cross_refs: list[CrossReference] = []
        
        # Patterns for cross-references
        patterns = [
            r"(?:see|refer to|see also|as shown in|as defined in)\s+(?:Section|Chapter|Article|Part|Table|Figure)\s+[\d\.]+",
            r"(?:Section|Chapter|Article|Part|Table|Figure)\s+[\d\.]+",
            r"above|below|previously|earlier|later",
        ]
        
        for element in elements:
            if not element.content:
                continue
                
            text = element.content
            for pattern in patterns:
                matches = re.finditer(pattern, text, re.IGNORECASE)
                for match in matches:
                    cross_refs.append(
                        CrossReference(
                            text=match.group(0),
                            target=None,  # Could be enhanced to resolve actual targets
                            anchor=element.anchor,
                        )
                    )
        
        return cross_refs

    def can_parse(self, content: bytes, filename: str | None = None) -> bool:
        """Check if content is a valid PDF."""
        # Check magic bytes
        if content[:4] == b"%PDF":
            return True

        # Check filename extension
        if filename and filename.lower().endswith(".pdf"):
            return True

        return False

