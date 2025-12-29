"""
Semantic chunking service using sentence-transformers for better chunk boundaries.
Based on RAG_Techniques-main semantic chunking approach.
"""

from typing import Any

from langchain_experimental.text_splitter import (
    SemanticChunker,
    BreakpointThresholdType,
)
from langchain_core.documents import Document

from config import get_logger
from services.storage.embeddings import get_embedding_service
from services.document.parsers.base import ParsedDocument
from services.document.chunker import DocumentChunk, ChunkAnchor

logger = get_logger(__name__)


class SemanticDocumentChunker:
    """
    Semantic document chunker that uses embeddings to create better chunk boundaries.
    
    Uses sentence-transformers to identify semantic breakpoints in text,
    creating chunks that maintain semantic coherence.
    """

    def __init__(
        self,
        breakpoint_threshold_type: BreakpointThresholdType = "percentile",
        breakpoint_threshold_amount: float = 90.0,
        use_mock_embeddings: bool = False,
    ) -> None:
        """
        Initialize the semantic chunker.

        Args:
            breakpoint_threshold_type: Type of threshold for semantic breakpoints
            breakpoint_threshold_amount: Amount for the threshold (percentile, std dev, etc.)
            use_mock_embeddings: Use mock embeddings for testing
        """
        self.breakpoint_threshold_type = breakpoint_threshold_type
        self.breakpoint_threshold_amount = breakpoint_threshold_amount
        self.use_mock_embeddings = use_mock_embeddings
        
        # Get embedding service for semantic chunking
        self._embedding_service = get_embedding_service(use_mock=use_mock_embeddings)
        self._semantic_chunker: SemanticChunker | None = None

    def _get_semantic_chunker(self) -> SemanticChunker:
        """Get or create the semantic chunker instance."""
        if self._semantic_chunker is None:
            # Create a LangChain-compatible embedding wrapper
            from langchain_core.embeddings import Embeddings
            
            class EmbeddingWrapper(Embeddings):
                """Wrapper to adapt our embedding service to LangChain interface."""
                
                def __init__(self, embedding_service: Any):
                    self.embedding_service = embedding_service
                
                def embed_documents(self, texts: list[str]) -> list[list[float]]:
                    """Embed multiple documents."""
                    return self.embedding_service.embed_texts(texts)
                
                def embed_query(self, text: str) -> list[float]:
                    """Embed a query."""
                    return self.embedding_service.embed_query(text)
            
            langchain_embeddings = EmbeddingWrapper(self._embedding_service)
            
            self._semantic_chunker = SemanticChunker(
                embeddings=langchain_embeddings,
                breakpoint_threshold_type=self.breakpoint_threshold_type,
                breakpoint_threshold_amount=self.breakpoint_threshold_amount,
            )
            
            logger.info(
                "Semantic chunker initialized",
                threshold_type=self.breakpoint_threshold_type,
                threshold_amount=self.breakpoint_threshold_amount,
            )
        
        return self._semantic_chunker

    def chunk_text(
        self,
        text: str,
        document_id: str | None = None,
        chunk_index_start: int = 0,
    ) -> list[DocumentChunk]:
        """
        Chunk text using semantic chunking.

        Args:
            text: Text to chunk
            document_id: Optional document ID for anchoring
            chunk_index_start: Starting index for chunks

        Returns:
            List of DocumentChunk objects
        """
        if not text.strip():
            return []

        try:
            semantic_chunker = self._get_semantic_chunker()
            
            # Create LangChain documents for semantic chunking
            langchain_docs = semantic_chunker.create_documents([text])
            
            chunks: list[DocumentChunk] = []
            for i, doc in enumerate(langchain_docs):
                chunk_index = chunk_index_start + i
                
                # Create anchor for semantic chunk
                anchor = ChunkAnchor(
                    chunk_id=f"{document_id}_{chunk_index}" if document_id else f"chunk_{chunk_index}",
                    document_id=document_id,
                    element_types=["semantic"],
                )
                
                chunk = DocumentChunk(
                    content=doc.page_content,
                    anchor=anchor,
                    chunk_index=chunk_index,
                    chunk_type="semantic",
                    token_count=self._estimate_tokens(doc.page_content),
                    metadata={
                        "semantic_chunk": True,
                        "threshold_type": self.breakpoint_threshold_type,
                        "threshold_amount": self.breakpoint_threshold_amount,
                    },
                )
                chunks.append(chunk)
            
            logger.debug(
                "Text chunked semantically",
                original_length=len(text),
                chunks_created=len(chunks),
                document_id=document_id,
            )
            
            return chunks
            
        except Exception as e:
            logger.exception(
                "Semantic chunking failed, falling back to empty result",
                error=str(e),
            )
            return []

    def chunk_parsed_document(
        self,
        document: ParsedDocument,
        document_id: str | None = None,
    ) -> list[DocumentChunk]:
        """
        Chunk a parsed document using semantic chunking.

        Args:
            document: ParsedDocument to chunk
            document_id: Optional document ID

        Returns:
            List of DocumentChunk objects
        """
        chunks: list[DocumentChunk] = []
        chunk_index = 0

        # Combine document elements into text sections
        sections = self._group_into_sections(document.elements)
        
        for section in sections:
            section_text = self._combine_section_text(section["elements"])
            if section_text:
                section_chunks = self.chunk_text(
                    section_text,
                    document_id=document_id,
                    chunk_index_start=chunk_index,
                )
                chunks.extend(section_chunks)
                chunk_index += len(section_chunks)

        # Process tables separately (keep them intact)
        for table_idx, table in enumerate(document.tables):
            table_chunk = self._create_table_chunk(
                table,
                chunk_index,
                document_id,
            )
            chunks.append(table_chunk)
            chunk_index += 1

        logger.info(
            "Document chunked semantically",
            total_chunks=len(chunks),
            document_id=document_id,
        )

        return chunks

    def _group_into_sections(
        self,
        elements: list[Any],
    ) -> list[dict[str, Any]]:
        """Group elements into sections based on headings."""
        from services.document.parsers.base import ElementType
        
        sections: list[dict[str, Any]] = []
        current_section: dict[str, Any] = {
            "heading": None,
            "elements": [],
        }

        for element in elements:
            if element.element_type == ElementType.HEADING:
                if current_section["elements"]:
                    sections.append(current_section)
                current_section = {
                    "heading": element.content,
                    "elements": [element],
                }
            elif element.element_type == ElementType.PAGE_BREAK:
                continue
            else:
                current_section["elements"].append(element)

        if current_section["elements"]:
            sections.append(current_section)

        return sections

    def _combine_section_text(self, elements: list[Any]) -> str:
        """Combine elements into a single text."""
        from services.document.parsers.base import ElementType
        
        parts = []
        for element in elements:
            if element.element_type == ElementType.HEADING:
                parts.append(f"\n\n{element.content}\n")
            elif element.element_type == ElementType.LIST_ITEM:
                parts.append(f"• {element.content}")
            elif element.element_type == ElementType.PARAGRAPH:
                parts.append(element.content)

        return "\n".join(parts)

    def _create_table_chunk(
        self,
        table: Any,
        chunk_index: int,
        document_id: str | None,
    ) -> DocumentChunk:
        """Create a chunk from a table, keeping it intact."""
        import hashlib
        import uuid
        
        # Convert table to text representation
        lines = []
        if table.caption:
            lines.append(f"Table: {table.caption}")

        if table.headers:
            lines.append(" | ".join(table.headers))
            lines.append("-" * 40)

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

        return DocumentChunk(
            content=content,
            anchor=anchor,
            chunk_index=chunk_index,
            chunk_type="table",
            token_count=self._estimate_tokens(content),
            metadata={
                "row_count": table.row_count,
                "column_count": table.column_count,
            },
        )

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count (roughly 4 chars per token for English)."""
        return len(text) // 4



