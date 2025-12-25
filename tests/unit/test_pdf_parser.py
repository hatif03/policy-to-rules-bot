"""
Unit tests for PDF parser.
"""

import pytest


class TestPDFParserBasics:
    """Basic tests for PDFParser."""

    def test_parser_initialization(self) -> None:
        """Test parser initialization with default settings."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser.heading_min_size == 12.0
        assert parser.paragraph_min_words == 3

    def test_parser_custom_settings(self) -> None:
        """Test parser initialization with custom settings."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser(heading_min_size=14.0, paragraph_min_words=5)
        assert parser.heading_min_size == 14.0
        assert parser.paragraph_min_words == 5

    def test_can_parse_pdf_magic(self) -> None:
        """Test PDF detection by magic bytes."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser.can_parse(b"%PDF-1.4 test content")
        assert not parser.can_parse(b"Not a PDF file")

    def test_can_parse_pdf_extension(self) -> None:
        """Test PDF detection by filename extension."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser.can_parse(b"random bytes", "document.pdf")
        assert parser.can_parse(b"random bytes", "DOCUMENT.PDF")
        assert not parser.can_parse(b"random bytes", "document.docx")


class TestListItemDetection:
    """Tests for list item detection."""

    def test_bullet_detection(self) -> None:
        """Test bullet point detection."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser._is_list_item("• Item one")
        assert parser._is_list_item("- Item two")
        assert parser._is_list_item("* Item three")

    def test_numbered_list_detection(self) -> None:
        """Test numbered list detection."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser._is_list_item("1. First item")
        assert parser._is_list_item("2) Second item")
        assert parser._is_list_item("a. Lettered item")

    def test_non_list_items(self) -> None:
        """Test that regular text is not detected as list items."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert not parser._is_list_item("Regular paragraph text")
        assert not parser._is_list_item("The price is $100")


class TestHeadingDetection:
    """Tests for heading detection."""

    def test_chapter_pattern(self) -> None:
        """Test CHAPTER heading detection."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser._is_heading("CHAPTER 1", [], 0)
        assert parser._is_heading("Chapter 2 - Introduction", [], 0)

    def test_section_pattern(self) -> None:
        """Test SECTION heading detection."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser._is_heading("SECTION 3", [], 0)
        assert parser._is_heading("Section 4.1", [], 0)

    def test_numbered_heading(self) -> None:
        """Test numbered heading detection."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser._is_heading("1. Introduction", [], 0)
        assert parser._is_heading("2.1. Overview", [], 0)

    def test_colon_ending_header(self) -> None:
        """Test heading ending with colon."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser._is_heading("Purpose:", [], 0)
        assert parser._is_heading("Definitions:", [], 0)


class TestHeadingLevel:
    """Tests for heading level detection."""

    def test_chapter_is_level_1(self) -> None:
        """Test that CHAPTER is level 1."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser._detect_heading_level("CHAPTER 1", [], 0) == 1
        assert parser._detect_heading_level("PART 1", [], 0) == 1

    def test_section_is_level_2(self) -> None:
        """Test that SECTION is level 2."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser._detect_heading_level("SECTION 1", [], 0) == 2
        assert parser._detect_heading_level("ARTICLE 1", [], 0) == 2
        assert parser._detect_heading_level("1. Overview", [], 0) == 2

    def test_subsection_levels(self) -> None:
        """Test subsection level detection."""
        from services.document.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        assert parser._detect_heading_level("1.1. Subsection", [], 0) == 3
        assert parser._detect_heading_level("1.1.1. Sub-subsection", [], 0) == 4


class TestDocumentElements:
    """Tests for DocumentElement dataclass."""

    def test_element_creation(self) -> None:
        """Test creating a document element."""
        from services.document.parsers.base import (
            DocumentElement,
            ElementType,
            SourceAnchor,
        )

        element = DocumentElement(
            element_type=ElementType.PARAGRAPH,
            content="Test paragraph content",
            anchor=SourceAnchor(page=1, paragraph_index=0),
        )
        assert element.element_type == ElementType.PARAGRAPH
        assert element.content == "Test paragraph content"
        assert element.anchor.page == 1

    def test_element_to_dict(self) -> None:
        """Test element serialization."""
        from services.document.parsers.base import (
            DocumentElement,
            ElementType,
            SourceAnchor,
        )

        element = DocumentElement(
            element_type=ElementType.HEADING,
            content="Test Heading",
            anchor=SourceAnchor(page=1),
            level=2,
        )
        data = element.to_dict()
        assert data["element_type"] == "heading"
        assert data["content"] == "Test Heading"
        assert data["level"] == 2


class TestTableData:
    """Tests for TableData dataclass."""

    def test_table_creation(self) -> None:
        """Test creating table data."""
        from services.document.parsers.base import TableData, SourceAnchor

        table = TableData(
            headers=["Name", "Value"],
            rows=[["Item 1", "100"], ["Item 2", "200"]],
            anchor=SourceAnchor(page=1, table_index=0),
        )
        assert table.row_count == 2
        assert table.column_count == 2

    def test_table_to_dict(self) -> None:
        """Test table serialization."""
        from services.document.parsers.base import TableData, SourceAnchor

        table = TableData(
            headers=["A", "B"],
            rows=[["1", "2"]],
            anchor=SourceAnchor(page=1),
            caption="Test table",
        )
        data = table.to_dict()
        assert data["headers"] == ["A", "B"]
        assert data["caption"] == "Test table"
        assert data["row_count"] == 1
        assert data["column_count"] == 2


class TestParsedDocument:
    """Tests for ParsedDocument dataclass."""

    def test_document_creation(self) -> None:
        """Test creating a parsed document."""
        from services.document.parsers.base import ParsedDocument

        doc = ParsedDocument(
            elements=[],
            tables=[],
            page_count=5,
            word_count=1000,
        )
        assert doc.page_count == 5
        assert doc.word_count == 1000

    def test_get_headings(self) -> None:
        """Test filtering headings from document."""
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
                    content="Title",
                    anchor=SourceAnchor(page=1),
                ),
                DocumentElement(
                    element_type=ElementType.PARAGRAPH,
                    content="Text",
                    anchor=SourceAnchor(page=1),
                ),
            ],
            tables=[],
        )
        headings = doc.get_headings()
        assert len(headings) == 1
        assert headings[0].content == "Title"


class TestParserFactory:
    """Tests for ParserFactory."""

    def test_factory_initialization(self) -> None:
        """Test factory initialization."""
        from services.document.parser_factory import ParserFactory

        factory = ParserFactory()
        assert len(factory.supported_formats) >= 1

    def test_get_pdf_parser(self) -> None:
        """Test getting PDF parser."""
        from services.document.parser_factory import ParserFactory
        from services.document.parsers.pdf_parser import PDFParser
        from database.models import DocumentFormat

        factory = ParserFactory()
        parser = factory.get_parser(DocumentFormat.PDF)
        assert isinstance(parser, PDFParser)

    def test_get_supported_formats(self) -> None:
        """Test that all supported formats return valid parsers."""
        from services.document.parser_factory import ParserFactory
        from services.document.parsers import PDFParser, DOCXParser, HTMLParser
        from database.models import DocumentFormat

        factory = ParserFactory()
        # All formats should now be supported
        assert isinstance(factory.get_parser(DocumentFormat.PDF), PDFParser)
        assert isinstance(factory.get_parser(DocumentFormat.DOCX), DOCXParser)
        assert isinstance(factory.get_parser(DocumentFormat.HTML), HTMLParser)

    def test_get_format_from_filename(self) -> None:
        """Test format detection from filename."""
        from services.document.parser_factory import ParserFactory
        from database.models import DocumentFormat

        factory = ParserFactory()
        assert factory.get_format_from_filename("doc.pdf") == DocumentFormat.PDF
        assert factory.get_format_from_filename("doc.docx") == DocumentFormat.DOCX
        assert factory.get_format_from_filename("doc.html") == DocumentFormat.HTML
        assert factory.get_format_from_filename("doc.unknown") is None

