"""
Document processing services for the Policy-to-Rules Generator.
Provides document parsing, structure extraction, and chunking capabilities.
"""

from services.document.parsers.base import BaseParser, ParsedDocument, DocumentElement
from services.document.parsers.pdf_parser import PDFParser
from services.document.parsers.docx_parser import DOCXParser
from services.document.parsers.html_parser import HTMLParser
from services.document.parser_factory import ParserFactory, get_parser_factory
from services.document.chunker import DocumentChunker, DocumentChunk, chunk_parsed_document
from services.document.anchor import RuleSourceAnchor, AnchorManager

__all__ = [
    "BaseParser",
    "ParsedDocument",
    "DocumentElement",
    "PDFParser",
    "DOCXParser",
    "HTMLParser",
    "ParserFactory",
    "get_parser_factory",
    "DocumentChunker",
    "DocumentChunk",
    "chunk_parsed_document",
    "RuleSourceAnchor",
    "AnchorManager",
]

