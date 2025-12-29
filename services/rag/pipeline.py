"""
RAG pipeline orchestrator that combines semantic chunking, retrieval, reranking, and compression.
"""

from typing import Any

from config import get_logger, settings
from services.document.chunker import DocumentChunk
from services.document.parsers.base import ParsedDocument
from services.rag.semantic_chunker import SemanticDocumentChunker
from services.rag.reranker import DocumentReranker
from services.rag.compressor import ContextualCompressor
from services.document.chunker import DocumentChunker

logger = get_logger(__name__)


class RAGPipeline:
    """
    Orchestrates the full RAG pipeline:
    1. Semantic chunking (optional)
    2. Retrieval (via vector store)
    3. Reranking (optional)
    4. Contextual compression (optional)
    """

    def __init__(
        self,
        use_semantic_chunking: bool | None = None,
        use_reranking: bool | None = None,
        use_compression: bool | None = None,
        reranker_model: str | None = None,
        semantic_breakpoint_type: str = "percentile",
        semantic_breakpoint_amount: float = 90.0,
    ) -> None:
        """
        Initialize the RAG pipeline.

        Args:
            use_semantic_chunking: Enable semantic chunking (defaults to settings)
            use_reranking: Enable reranking (defaults to settings)
            use_compression: Enable compression (defaults to settings)
            reranker_model: Reranker model name
            semantic_breakpoint_type: Type of semantic breakpoint threshold
            semantic_breakpoint_amount: Amount for semantic breakpoint threshold
        """
        # Use settings if not explicitly provided
        self.use_semantic_chunking = (
            use_semantic_chunking
            if use_semantic_chunking is not None
            else getattr(settings, "rag_use_semantic_chunking", False)
        )
        self.use_reranking = (
            use_reranking
            if use_reranking is not None
            else getattr(settings, "rag_use_reranking", False)
        )
        self.use_compression = (
            use_compression
            if use_compression is not None
            else getattr(settings, "rag_use_compression", False)
        )
        
        # Initialize components
        self._semantic_chunker: SemanticDocumentChunker | None = None
        self._reranker: DocumentReranker | None = None
        self._compressor: ContextualCompressor | None = None
        
        if self.use_semantic_chunking:
            self._semantic_chunker = SemanticDocumentChunker(
                breakpoint_threshold_type=semantic_breakpoint_type,
                breakpoint_threshold_amount=semantic_breakpoint_amount,
            )
        
        if self.use_reranking:
            model_name = reranker_model or getattr(
                settings, "reranker_model", "cross-encoder/ms-marco-MiniLM-L-6-v2"
            )
            self._reranker = DocumentReranker(model_name=model_name)
        
        if self.use_compression:
            self._compressor = ContextualCompressor()
        
        # Fallback to regular chunker if semantic chunking is disabled
        self._regular_chunker = DocumentChunker()
        
        logger.info(
            "RAG pipeline initialized",
            semantic_chunking=self.use_semantic_chunking,
            reranking=self.use_reranking,
            compression=self.use_compression,
        )

    def chunk_document(
        self,
        document: ParsedDocument,
        document_id: str | None = None,
    ) -> list[DocumentChunk]:
        """
        Chunk a document using semantic or regular chunking.

        Args:
            document: ParsedDocument to chunk
            document_id: Optional document ID

        Returns:
            List of DocumentChunk objects
        """
        if self.use_semantic_chunking and self._semantic_chunker:
            logger.info("Using semantic chunking")
            return self._semantic_chunker.chunk_parsed_document(document, document_id)
        else:
            logger.info("Using regular chunking")
            return self._regular_chunker.chunk_document(document, document_id)

    def rerank_chunks(
        self,
        query: str,
        chunks: list[DocumentChunk],
        top_k: int | None = None,
    ) -> list[DocumentChunk]:
        """
        Rerank chunks based on query relevance.

        Args:
            query: Query text
            chunks: List of chunks to rerank
            top_k: Number of top chunks to return

        Returns:
            Reranked list of chunks
        """
        if not self.use_reranking or not self._reranker:
            # Return original chunks if reranking is disabled
            return chunks[:top_k] if top_k else chunks
        
        scored_chunks = self._reranker.rerank(query, chunks, top_k)
        return [chunk for chunk, _ in scored_chunks]

    async def compress_chunks(
        self,
        query: str,
        chunks: list[DocumentChunk],
    ) -> list[DocumentChunk]:
        """
        Compress chunks to extract only query-relevant content.

        Args:
            query: Query text
            chunks: List of chunks to compress

        Returns:
            Compressed list of chunks
        """
        if not self.use_compression or not self._compressor:
            # Return original chunks if compression is disabled
            return chunks
        
        return await self._compressor.compress_chunks(query, chunks)

    async def process_query(
        self,
        query: str,
        retrieved_chunks: list[DocumentChunk],
        top_k: int | None = None,
    ) -> list[DocumentChunk]:
        """
        Process a query through the full RAG pipeline (reranking + compression).

        Args:
            query: Query text
            retrieved_chunks: Chunks retrieved from vector store
            top_k: Number of chunks to return

        Returns:
            Processed chunks ready for LLM context
        """
        # Step 1: Rerank (if enabled)
        chunks = self.rerank_chunks(query, retrieved_chunks, top_k)
        
        # Step 2: Compress (if enabled)
        if self.use_compression:
            chunks = await self.compress_chunks(query, chunks)
        
        return chunks



