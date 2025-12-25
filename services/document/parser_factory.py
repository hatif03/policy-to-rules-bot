"""
Parser factory for selecting appropriate document parser.
"""

from pathlib import Path

from config import get_logger
from database.models import DocumentFormat
from services.document.parsers.base import BaseParser, ParsedDocument
from services.document.parsers.pdf_parser import PDFParser
from services.document.parsers.docx_parser import DOCXParser
from services.document.parsers.html_parser import HTMLParser

logger = get_logger(__name__)


class ParserFactory:
    """
    Factory for creating document parsers based on format or content.
    Automatically selects the appropriate parser for each document type.
    """

    def __init__(self) -> None:
        """Initialize the parser factory with available parsers."""
        self._parsers: dict[DocumentFormat, BaseParser] = {
            DocumentFormat.PDF: PDFParser(),
            DocumentFormat.DOCX: DOCXParser(),
            DocumentFormat.HTML: HTMLParser(),
        }

    def get_parser(self, format: DocumentFormat) -> BaseParser:
        """
        Get parser for a specific document format.

        Args:
            format: Document format

        Returns:
            Appropriate parser instance

        Raises:
            ValueError: If no parser is available for the format
        """
        parser = self._parsers.get(format)
        if parser is None:
            raise ValueError(f"No parser available for format: {format.value}")
        return parser

    def get_parser_for_file(
        self,
        content: bytes,
        filename: str | None = None,
    ) -> BaseParser:
        """
        Auto-detect and get parser for file content.

        Args:
            content: File content as bytes
            filename: Optional filename for format hints

        Returns:
            Appropriate parser instance

        Raises:
            ValueError: If no parser can handle the content
        """
        # Try each parser
        for format, parser in self._parsers.items():
            if parser.can_parse(content, filename):
                logger.debug(
                    "Selected parser for file",
                    filename=filename,
                    parser=format.value,
                )
                return parser

        raise ValueError(
            f"No parser can handle the content"
            + (f" (filename: {filename})" if filename else "")
        )

    def parse(
        self,
        content: bytes,
        format: DocumentFormat | None = None,
        filename: str | None = None,
    ) -> ParsedDocument:
        """
        Parse document content.

        Args:
            content: Document content as bytes
            format: Optional document format (auto-detected if not provided)
            filename: Optional filename for format hints

        Returns:
            ParsedDocument with extracted elements
        """
        if format:
            parser = self.get_parser(format)
        else:
            parser = self.get_parser_for_file(content, filename)

        return parser.parse(content)

    def get_format_from_filename(self, filename: str) -> DocumentFormat | None:
        """
        Determine document format from filename extension.

        Args:
            filename: Filename with extension

        Returns:
            DocumentFormat or None if unknown
        """
        extension = Path(filename).suffix.lower()
        extension_map = {
            ".pdf": DocumentFormat.PDF,
            ".docx": DocumentFormat.DOCX,
            ".html": DocumentFormat.HTML,
            ".htm": DocumentFormat.HTML,
        }
        return extension_map.get(extension)

    @property
    def supported_formats(self) -> list[DocumentFormat]:
        """Get list of supported document formats."""
        return list(self._parsers.keys())


# Global parser factory instance
_parser_factory: ParserFactory | None = None


def get_parser_factory() -> ParserFactory:
    """
    Get the global parser factory instance.

    Returns:
        ParserFactory instance
    """
    global _parser_factory
    if _parser_factory is None:
        _parser_factory = ParserFactory()
    return _parser_factory

