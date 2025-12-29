"""
Reranking service for improving retrieval quality.
Based on RAG_Techniques-main reranking approach.
"""

from typing import Any

from sentence_transformers import CrossEncoder

from config import get_logger
from services.document.chunker import DocumentChunk

logger = get_logger(__name__)


class DocumentReranker:
    """
    Reranker service using Cross-Encoder models for better relevance scoring.
    
    Reranks retrieved chunks based on query-document relevance using
    a cross-encoder model that considers both query and document together.
    """

    def __init__(
        self,
        model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
    ) -> None:
        """
        Initialize the reranker.

        Args:
            model_name: Cross-encoder model name from sentence-transformers
        """
        self.model_name = model_name
        self._model: CrossEncoder | None = None

    def _load_model(self) -> CrossEncoder:
        """Lazily load the cross-encoder model."""
        if self._model is None:
            logger.info("Loading reranker model", model=self.model_name)
            self._model = CrossEncoder(self.model_name)
            logger.info("Reranker model loaded")
        return self._model

    def rerank(
        self,
        query: str,
        chunks: list[DocumentChunk],
        top_k: int | None = None,
    ) -> list[tuple[DocumentChunk, float]]:
        """
        Rerank chunks based on query relevance.

        Args:
            query: Query text
            chunks: List of chunks to rerank
            top_k: Number of top chunks to return (None = return all)

        Returns:
            List of (chunk, score) tuples sorted by relevance (highest first)
        """
        if not chunks:
            return []

        if len(chunks) == 1:
            # No need to rerank a single chunk
            return [(chunks[0], 1.0)]

        try:
            model = self._load_model()
            
            # Create query-document pairs
            pairs = [[query, chunk.content] for chunk in chunks]
            
            # Get relevance scores
            scores = model.predict(pairs)
            
            # Combine chunks with scores
            scored_chunks = list(zip(chunks, scores))
            
            # Sort by score (descending)
            scored_chunks.sort(key=lambda x: x[1], reverse=True)
            
            # Return top_k if specified
            if top_k is not None:
                scored_chunks = scored_chunks[:top_k]
            
            logger.debug(
                "Chunks reranked",
                query_length=len(query),
                chunks_reranked=len(chunks),
                top_k=top_k or len(chunks),
                top_score=round(scored_chunks[0][1], 4) if scored_chunks else 0.0,
            )
            
            return scored_chunks
            
        except Exception as e:
            logger.exception(
                "Reranking failed, returning original order",
                error=str(e),
            )
            # Return chunks with default score of 1.0
            return [(chunk, 1.0) for chunk in chunks]

    def rerank_documents(
        self,
        query: str,
        documents: list[dict[str, Any]],
        content_key: str = "content",
        top_k: int | None = None,
    ) -> list[tuple[dict[str, Any], float]]:
        """
        Rerank generic documents based on query relevance.

        Args:
            query: Query text
            documents: List of document dicts
            content_key: Key in document dict containing content
            top_k: Number of top documents to return

        Returns:
            List of (document, score) tuples sorted by relevance
        """
        if not documents:
            return []

        try:
            model = self._load_model()
            
            # Create query-document pairs
            pairs = [[query, doc.get(content_key, "")] for doc in documents]
            
            # Get relevance scores
            scores = model.predict(pairs)
            
            # Combine documents with scores
            scored_docs = list(zip(documents, scores))
            
            # Sort by score (descending)
            scored_docs.sort(key=lambda x: x[1], reverse=True)
            
            # Return top_k if specified
            if top_k is not None:
                scored_docs = scored_docs[:top_k]
            
            return scored_docs
            
        except Exception as e:
            logger.exception(
                "Document reranking failed, returning original order",
                error=str(e),
            )
            return [(doc, 1.0) for doc in documents]



