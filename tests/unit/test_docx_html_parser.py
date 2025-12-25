"""
Unit tests for DOCX and HTML parsers.
"""

import pytest


class TestDOCXParserBasics:
    """Basic tests for DOCXParser."""

    def test_parser_initialization(self) -> None:
        """Test parser initialization."""
        from services.document.parsers.docx_parser import DOCXParser

        parser = DOCXParser()
        assert parser.paragraph_min_words == 3

    def test_parser_custom_settings(self) -> None:
        """Test parser initialization with custom settings."""
        from services.document.parsers.docx_parser import DOCXParser

        parser = DOCXParser(paragraph_min_words=5)
        assert parser.paragraph_min_words == 5

    def test_can_parse_docx_extension(self) -> None:
        """Test DOCX detection by filename extension."""
        from services.document.parsers.docx_parser import DOCXParser

        parser = DOCXParser()
        assert parser.can_parse(b"random bytes", "document.docx")
        assert parser.can_parse(b"random bytes", "DOCUMENT.DOCX")
        assert not parser.can_parse(b"random bytes", "document.pdf")

    def test_can_parse_docx_magic(self) -> None:
        """Test DOCX detection by magic bytes (ZIP)."""
        from services.document.parsers.docx_parser import DOCXParser

        parser = DOCXParser()
        # DOCX is a ZIP file, so it starts with PK
        zip_content = b"PK\x03\x04" + b"word/" * 100  # Simulated DOCX content
        assert parser.can_parse(zip_content)


class TestDOCXHeadingLevel:
    """Tests for DOCX heading level detection."""

    def test_heading_1_style(self) -> None:
        """Test Heading 1 style detection."""
        from services.document.parsers.docx_parser import DOCXParser

        parser = DOCXParser()
        assert parser._get_heading_level("Heading 1") == 1
        assert parser._get_heading_level("heading 1") == 1

    def test_heading_levels(self) -> None:
        """Test various heading levels."""
        from services.document.parsers.docx_parser import DOCXParser

        parser = DOCXParser()
        assert parser._get_heading_level("Heading 2") == 2
        assert parser._get_heading_level("Heading 3") == 3
        assert parser._get_heading_level("Heading 4") == 4

    def test_title_style(self) -> None:
        """Test Title style is level 1."""
        from services.document.parsers.docx_parser import DOCXParser

        parser = DOCXParser()
        assert parser._get_heading_level("Title") == 1

    def test_subtitle_style(self) -> None:
        """Test Subtitle style is level 2."""
        from services.document.parsers.docx_parser import DOCXParser

        parser = DOCXParser()
        assert parser._get_heading_level("Subtitle") == 2

    def test_non_heading_style(self) -> None:
        """Test non-heading styles return None."""
        from services.document.parsers.docx_parser import DOCXParser

        parser = DOCXParser()
        assert parser._get_heading_level("Normal") is None
        assert parser._get_heading_level("") is None


class TestHTMLParserBasics:
    """Basic tests for HTMLParser."""

    def test_parser_initialization(self) -> None:
        """Test parser initialization."""
        from services.document.parsers.html_parser import HTMLParser

        parser = HTMLParser()
        assert parser.bs_parser == "lxml"

    def test_parser_custom_parser(self) -> None:
        """Test parser with custom BS parser."""
        from services.document.parsers.html_parser import HTMLParser

        parser = HTMLParser(parser="html.parser")
        assert parser.bs_parser == "html.parser"

    def test_can_parse_html_extension(self) -> None:
        """Test HTML detection by filename extension."""
        from services.document.parsers.html_parser import HTMLParser

        parser = HTMLParser()
        assert parser.can_parse(b"random bytes", "document.html")
        assert parser.can_parse(b"random bytes", "document.htm")
        assert parser.can_parse(b"random bytes", "DOCUMENT.HTML")
        assert not parser.can_parse(b"random bytes", "document.pdf")

    def test_can_parse_html_content(self) -> None:
        """Test HTML detection by content."""
        from services.document.parsers.html_parser import HTMLParser

        parser = HTMLParser()
        assert parser.can_parse(b"<!DOCTYPE html><html><body>Test</body></html>")
        assert parser.can_parse(b"<html><head></head><body>Test</body></html>")
        assert not parser.can_parse(b"Just plain text without HTML")


class TestHTMLParserExtraction:
    """Tests for HTML content extraction."""

    def test_extract_text_simple(self) -> None:
        """Test simple text extraction."""
        from services.document.parsers.html_parser import HTMLParser

        parser = HTMLParser()
        html = b"<html><body><p>Hello World</p></body></html>"
        text = parser.extract_text(html)
        assert "Hello World" in text

    def test_extract_text_removes_scripts(self) -> None:
        """Test that scripts are removed from extracted text."""
        from services.document.parsers.html_parser import HTMLParser

        parser = HTMLParser()
        html = b"<html><body><p>Content</p><script>alert('test')</script></body></html>"
        text = parser.extract_text(html)
        assert "Content" in text
        assert "alert" not in text

    def test_extract_text_removes_styles(self) -> None:
        """Test that styles are removed from extracted text."""
        from services.document.parsers.html_parser import HTMLParser

        parser = HTMLParser()
        html = b"<html><body><p>Content</p><style>body{color:red}</style></body></html>"
        text = parser.extract_text(html)
        assert "Content" in text
        assert "color" not in text


class TestHTMLParsing:
    """Tests for HTML parsing functionality."""

    def test_parse_headings(self) -> None:
        """Test heading extraction."""
        from services.document.parsers.html_parser import HTMLParser
        from services.document.parsers.base import ElementType

        parser = HTMLParser()
        html = b"""
        <html><body>
            <h1>Main Title</h1>
            <h2>Section</h2>
            <p>Paragraph content here.</p>
        </body></html>
        """
        doc = parser.parse(html)
        
        headings = doc.get_headings()
        assert len(headings) >= 2
        
        h1 = next((h for h in headings if h.level == 1), None)
        assert h1 is not None
        assert h1.content == "Main Title"

    def test_parse_tables(self) -> None:
        """Test table extraction."""
        from services.document.parsers.html_parser import HTMLParser

        parser = HTMLParser()
        html = b"""
        <html><body>
            <table>
                <thead><tr><th>Name</th><th>Value</th></tr></thead>
                <tbody>
                    <tr><td>Item 1</td><td>100</td></tr>
                    <tr><td>Item 2</td><td>200</td></tr>
                </tbody>
            </table>
        </body></html>
        """
        doc = parser.parse(html)
        
        assert len(doc.tables) == 1
        table = doc.tables[0]
        assert table.headers == ["Name", "Value"]
        assert len(table.rows) == 2
        assert table.rows[0] == ["Item 1", "100"]

    def test_parse_lists(self) -> None:
        """Test list extraction."""
        from services.document.parsers.html_parser import HTMLParser
        from services.document.parsers.base import ElementType

        parser = HTMLParser()
        html = b"""
        <html><body>
            <ul>
                <li>Item one</li>
                <li>Item two</li>
            </ul>
        </body></html>
        """
        doc = parser.parse(html)
        
        list_items = [e for e in doc.elements if e.element_type == ElementType.LIST_ITEM]
        assert len(list_items) == 2
        assert list_items[0].content == "Item one"


class TestParserFactoryUpdated:
    """Tests for updated ParserFactory with all parsers."""

    def test_factory_has_all_parsers(self) -> None:
        """Test factory has PDF, DOCX, and HTML parsers."""
        from services.document.parser_factory import ParserFactory
        from database.models import DocumentFormat

        factory = ParserFactory()
        formats = factory.supported_formats
        
        assert DocumentFormat.PDF in formats
        assert DocumentFormat.DOCX in formats
        assert DocumentFormat.HTML in formats

    def test_get_docx_parser(self) -> None:
        """Test getting DOCX parser."""
        from services.document.parser_factory import ParserFactory
        from services.document.parsers.docx_parser import DOCXParser
        from database.models import DocumentFormat

        factory = ParserFactory()
        parser = factory.get_parser(DocumentFormat.DOCX)
        assert isinstance(parser, DOCXParser)

    def test_get_html_parser(self) -> None:
        """Test getting HTML parser."""
        from services.document.parser_factory import ParserFactory
        from services.document.parsers.html_parser import HTMLParser
        from database.models import DocumentFormat

        factory = ParserFactory()
        parser = factory.get_parser(DocumentFormat.HTML)
        assert isinstance(parser, HTMLParser)

    def test_auto_detect_pdf(self) -> None:
        """Test auto-detection of PDF files."""
        from services.document.parser_factory import ParserFactory
        from services.document.parsers.pdf_parser import PDFParser

        factory = ParserFactory()
        parser = factory.get_parser_for_file(b"%PDF-1.4 test")
        assert isinstance(parser, PDFParser)

    def test_auto_detect_html(self) -> None:
        """Test auto-detection of HTML files."""
        from services.document.parser_factory import ParserFactory
        from services.document.parsers.html_parser import HTMLParser

        factory = ParserFactory()
        parser = factory.get_parser_for_file(b"<!DOCTYPE html><html></html>")
        assert isinstance(parser, HTMLParser)

