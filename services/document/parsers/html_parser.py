"""
HTML document parser using BeautifulSoup.
Extracts structured content including headings, paragraphs, tables, and lists.
"""

import io
import re
from typing import BinaryIO

from bs4 import BeautifulSoup, NavigableString, Tag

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


class HTMLParser(BaseParser):
    """
    HTML parser using BeautifulSoup for structure extraction.
    
    Extracts:
    - Headings (h1-h6)
    - Paragraphs (p)
    - Tables (table)
    - Lists (ul, ol)
    """

    HEADING_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6"]
    LIST_TAGS = ["ul", "ol"]
    
    def __init__(self, parser: str = "lxml") -> None:
        """
        Initialize HTML parser.

        Args:
            parser: BeautifulSoup parser to use (lxml, html.parser, html5lib)
        """
        self.bs_parser = parser

    def parse(self, content: bytes | BinaryIO) -> ParsedDocument:
        """
        Parse HTML content and extract structured elements.

        Args:
            content: HTML content as bytes or file-like object

        Returns:
            ParsedDocument with extracted elements
        """
        if isinstance(content, BinaryIO) or hasattr(content, "read"):
            content = content.read()

        if isinstance(content, bytes):
            # Try to decode with common encodings
            for encoding in ["utf-8", "latin-1", "cp1252"]:
                try:
                    text = content.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                text = content.decode("utf-8", errors="ignore")
        else:
            text = content

        elements: list[DocumentElement] = []
        tables: list[TableData] = []
        all_text_parts: list[str] = []

        try:
            soup = BeautifulSoup(text, self.bs_parser)

            # Remove script and style elements
            for script in soup(["script", "style", "meta", "link"]):
                script.decompose()

            # Find main content area (body or article)
            main_content = soup.find("article") or soup.find("main") or soup.find("body") or soup

            paragraph_index = 0
            table_index = 0

            # Process elements
            for element in main_content.descendants:
                if isinstance(element, NavigableString):
                    continue
                if not isinstance(element, Tag):
                    continue

                tag_name = element.name.lower()

                # Headings
                if tag_name in self.HEADING_TAGS:
                    heading_element = self._process_heading(element, paragraph_index)
                    if heading_element:
                        elements.append(heading_element)
                        all_text_parts.append(heading_element.content)

                # Paragraphs
                elif tag_name == "p":
                    para_element = self._process_paragraph(element, paragraph_index)
                    if para_element:
                        elements.append(para_element)
                        all_text_parts.append(para_element.content)
                        paragraph_index += 1

                # Tables
                elif tag_name == "table":
                    table_data = self._process_table(element, table_index)
                    if table_data:
                        tables.append(table_data)
                        table_index += 1

                # Lists
                elif tag_name in self.LIST_TAGS:
                    list_elements = self._process_list(element, paragraph_index)
                    elements.extend(list_elements)
                    for le in list_elements:
                        all_text_parts.append(le.content)

            raw_text = "\n\n".join(all_text_parts)
            word_count = self.count_words(raw_text)

            # Extract metadata
            metadata = self._extract_metadata(soup)

            logger.info(
                "HTML parsed successfully",
                elements=len(elements),
                tables=len(tables),
                words=word_count,
            )

            return ParsedDocument(
                elements=elements,
                tables=tables,
                metadata=metadata,
                page_count=0,
                word_count=word_count,
                raw_text=raw_text,
            )

        except Exception as e:
            logger.exception("HTML parsing failed", error=str(e))
            raise ValueError(f"Failed to parse HTML: {str(e)}")

    def _process_heading(
        self,
        element: Tag,
        paragraph_index: int,
    ) -> DocumentElement | None:
        """Process a heading element."""
        text = element.get_text(strip=True)
        if not text:
            return None

        tag_name = element.name.lower()
        level = int(tag_name[1])  # h1 -> 1, h2 -> 2, etc.

        # Get element ID for anchoring
        element_id = element.get("id")

        return DocumentElement(
            element_type=ElementType.HEADING,
            content=text,
            anchor=SourceAnchor(paragraph_index=paragraph_index),
            level=level,
            metadata={"tag": tag_name, "id": element_id} if element_id else {"tag": tag_name},
        )

    def _process_paragraph(
        self,
        element: Tag,
        paragraph_index: int,
    ) -> DocumentElement | None:
        """Process a paragraph element."""
        text = element.get_text(strip=True)
        if not text or len(text.split()) < 3:
            return None

        return DocumentElement(
            element_type=ElementType.PARAGRAPH,
            content=text,
            anchor=SourceAnchor(paragraph_index=paragraph_index),
        )

    def _process_table(
        self,
        element: Tag,
        table_index: int,
    ) -> TableData | None:
        """Process a table element."""
        # Find header row
        headers: list[str] = []
        rows: list[list[str]] = []

        # Try thead first
        thead = element.find("thead")
        if thead:
            header_row = thead.find("tr")
            if header_row:
                headers = [
                    th.get_text(strip=True)
                    for th in header_row.find_all(["th", "td"])
                ]

        # Process body rows
        tbody = element.find("tbody") or element
        for tr in tbody.find_all("tr"):
            cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
            if cells:
                # If no headers yet and this looks like a header row
                if not headers and tr.find("th"):
                    headers = cells
                else:
                    rows.append(cells)

        # If still no headers, use first row
        if not headers and rows:
            headers = rows.pop(0)

        if not headers and not rows:
            return None

        # Get caption if exists
        caption = None
        caption_el = element.find("caption")
        if caption_el:
            caption = caption_el.get_text(strip=True)

        return TableData(
            headers=headers,
            rows=rows,
            anchor=SourceAnchor(table_index=table_index),
            caption=caption,
        )

    def _process_list(
        self,
        element: Tag,
        paragraph_index: int,
    ) -> list[DocumentElement]:
        """Process a list element."""
        list_elements: list[DocumentElement] = []

        for li in element.find_all("li", recursive=False):
            text = li.get_text(strip=True)
            if text:
                list_elements.append(
                    DocumentElement(
                        element_type=ElementType.LIST_ITEM,
                        content=text,
                        anchor=SourceAnchor(paragraph_index=paragraph_index),
                        metadata={"list_type": element.name},  # ul or ol
                    )
                )

        return list_elements

    def _extract_metadata(self, soup: BeautifulSoup) -> dict:
        """Extract HTML metadata."""
        metadata = {}

        # Title
        title_tag = soup.find("title")
        if title_tag:
            metadata["title"] = title_tag.get_text(strip=True)

        # Meta tags
        for meta in soup.find_all("meta"):
            name = meta.get("name", "").lower()
            content = meta.get("content", "")
            if name and content:
                if name in ["author", "description", "keywords"]:
                    metadata[name] = content

        return metadata

    def extract_text(self, content: bytes | BinaryIO) -> str:
        """Extract plain text from HTML."""
        if isinstance(content, BinaryIO) or hasattr(content, "read"):
            content = content.read()

        if isinstance(content, bytes):
            content = content.decode("utf-8", errors="ignore")

        try:
            soup = BeautifulSoup(content, self.bs_parser)

            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()

            text = soup.get_text(separator="\n")
            # Clean up whitespace
            lines = [line.strip() for line in text.splitlines()]
            text = "\n".join(line for line in lines if line)
            return text

        except Exception as e:
            logger.exception("HTML text extraction failed", error=str(e))
            raise ValueError(f"Failed to extract text from HTML: {str(e)}")

    def can_parse(self, content: bytes, filename: str | None = None) -> bool:
        """Check if content is valid HTML."""
        # Check for HTML-like patterns
        content_start = content[:500].lower()
        if b"<!doctype html" in content_start or b"<html" in content_start:
            return True

        # Check filename extension
        if filename:
            lower_name = filename.lower()
            if lower_name.endswith(".html") or lower_name.endswith(".htm"):
                return True

        return False

