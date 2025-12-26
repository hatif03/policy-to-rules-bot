"""
Vector store service using pgvector for semantic search.
Provides embedding storage and retrieval for RAG.
"""

import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings, get_logger
from services.document.chunker import DocumentChunk

logger = get_logger(__name__)


class VectorStore:
    """
    Vector store using PostgreSQL with pgvector extension.
    Provides efficient semantic search capabilities for RAG.
    """

    def __init__(self, embedding_dimension: int | None = None) -> None:
        """
        Initialize the vector store.

        Args:
            embedding_dimension: Dimension of embeddings (defaults to settings)
        """
        self.embedding_dimension = embedding_dimension or settings.embedding_dimension

    async def ensure_extension(self, session: AsyncSession) -> None:
        """Ensure pgvector extension is installed."""
        try:
            await session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await session.commit()
            logger.info("pgvector extension ensured")
        except Exception as e:
            logger.warning("Failed to create pgvector extension", error=str(e))
            await session.rollback()

    async def store_embedding(
        self,
        session: AsyncSession,
        chunk_id: str,
        document_id: str,
        embedding: list[float],
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """
        Store an embedding for a document chunk.

        Args:
            session: Database session
            chunk_id: Chunk identifier
            document_id: Document identifier
            embedding: Embedding vector
            content: Original text content
            metadata: Optional metadata
        """
        import json
        from sqlalchemy import bindparam
        
        # Format embedding as pgvector array string (safe - only contains numbers and commas)
        embedding_str = f"[{','.join(str(x) for x in embedding)}]"
        
        # Format metadata as JSON string
        metadata_json = json.dumps(metadata or {})

        # Use raw SQL with bindparam for proper type handling
        # For pgvector, we need to cast the string to vector type
        query = text("""
            INSERT INTO chunk_embeddings (id, document_id, chunk_id, embedding, content, metadata)
            VALUES (
                gen_random_uuid(), 
                :document_id, 
                :chunk_id, 
                CAST(:embedding AS vector), 
                :content, 
                CAST(:metadata AS jsonb)
            )
            ON CONFLICT (chunk_id) DO UPDATE SET
                embedding = EXCLUDED.embedding,
                content = EXCLUDED.content,
                metadata = EXCLUDED.metadata,
                updated_at = NOW()
        """)

        await session.execute(
            query,
            {
                "document_id": document_id,
                "chunk_id": chunk_id,
                "embedding": embedding_str,
                "content": content,
                "metadata": metadata_json,
            },
        )

    async def store_embeddings_batch(
        self,
        session: AsyncSession,
        document_id: str,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        """
        Store multiple embeddings in a batch.

        Args:
            session: Database session
            document_id: Document identifier
            chunks: List of document chunks
            embeddings: Corresponding embeddings
        """
        if len(chunks) != len(embeddings):
            raise ValueError("Chunks and embeddings must have same length")

        for chunk, embedding in zip(chunks, embeddings):
            await self.store_embedding(
                session=session,
                chunk_id=chunk.anchor.chunk_id,
                document_id=document_id,
                embedding=embedding,
                content=chunk.content,
                metadata=chunk.to_dict().get("metadata"),
            )

        await session.commit()
        logger.info(
            "Stored embeddings batch",
            count=len(chunks),
            document_id=document_id,
        )

    async def search_similar(
        self,
        session: AsyncSession,
        query_embedding: list[float],
        limit: int = 10,
        document_id: str | None = None,
        similarity_threshold: float = 0.0,
    ) -> list[dict[str, Any]]:
        """
        Search for similar chunks using cosine similarity.

        Args:
            session: Database session
            query_embedding: Query embedding vector
            limit: Maximum number of results
            document_id: Optional filter by document
            similarity_threshold: Minimum similarity score

        Returns:
            List of similar chunks with scores
        """
        embedding_str = f"[{','.join(str(x) for x in query_embedding)}]"

        # Build query with optional document filter
        if document_id:
            query = text("""
                SELECT 
                    chunk_id,
                    document_id,
                    content,
                    metadata,
                    1 - (embedding <=> :embedding::vector) as similarity
                FROM chunk_embeddings
                WHERE document_id = :document_id
                  AND 1 - (embedding <=> :embedding::vector) >= :threshold
                ORDER BY embedding <=> :embedding::vector
                LIMIT :limit
            """)
            params = {
                "embedding": embedding_str,
                "document_id": document_id,
                "threshold": similarity_threshold,
                "limit": limit,
            }
        else:
            query = text("""
                SELECT 
                    chunk_id,
                    document_id,
                    content,
                    metadata,
                    1 - (embedding <=> :embedding::vector) as similarity
                FROM chunk_embeddings
                WHERE 1 - (embedding <=> :embedding::vector) >= :threshold
                ORDER BY embedding <=> :embedding::vector
                LIMIT :limit
            """)
            params = {
                "embedding": embedding_str,
                "threshold": similarity_threshold,
                "limit": limit,
            }

        result = await session.execute(query, params)
        rows = result.fetchall()

        return [
            {
                "chunk_id": row.chunk_id,
                "document_id": row.document_id,
                "content": row.content,
                "metadata": row.metadata,
                "similarity": float(row.similarity),
            }
            for row in rows
        ]

    async def delete_document_embeddings(
        self,
        session: AsyncSession,
        document_id: str,
    ) -> int:
        """
        Delete all embeddings for a document.

        Args:
            session: Database session
            document_id: Document identifier

        Returns:
            Number of deleted embeddings
        """
        query = text("""
            DELETE FROM chunk_embeddings
            WHERE document_id = :document_id
        """)
        result = await session.execute(query, {"document_id": document_id})
        await session.commit()
        
        deleted_count = result.rowcount
        logger.info(
            "Deleted document embeddings",
            document_id=document_id,
            count=deleted_count,
        )
        return deleted_count

    async def get_chunk_embedding(
        self,
        session: AsyncSession,
        chunk_id: str,
    ) -> dict[str, Any] | None:
        """
        Get embedding and content for a specific chunk.

        Args:
            session: Database session
            chunk_id: Chunk identifier

        Returns:
            Chunk data with embedding or None if not found
        """
        query = text("""
            SELECT chunk_id, document_id, content, metadata, embedding::text
            FROM chunk_embeddings
            WHERE chunk_id = :chunk_id
        """)
        result = await session.execute(query, {"chunk_id": chunk_id})
        row = result.fetchone()

        if row is None:
            return None

        # Parse embedding from pgvector string format
        embedding_str = row.embedding
        if embedding_str:
            # Format is "[1.0,2.0,3.0]"
            embedding = [
                float(x) for x in embedding_str.strip("[]").split(",")
            ]
        else:
            embedding = []

        return {
            "chunk_id": row.chunk_id,
            "document_id": row.document_id,
            "content": row.content,
            "metadata": row.metadata,
            "embedding": embedding,
        }


# Global vector store instance
_vector_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    """Get the global vector store instance."""
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store

