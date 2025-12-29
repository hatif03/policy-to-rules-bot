"""
Script to inspect the database and view stored vectors.
Shows statistics about documents, chunks, and embeddings.
"""

import asyncio
import json
from typing import Any

from sqlalchemy import text, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.connection import DatabaseSessionManager, db_manager
from database.models import Document, DocumentChunk, Base


async def get_vector_statistics(session: AsyncSession) -> dict[str, Any]:
    """Get statistics about stored vectors."""
    # Total embeddings count
    total_query = text("SELECT COUNT(*) as count FROM chunk_embeddings")
    result = await session.execute(total_query)
    total_count = result.scalar_one()

    # Embeddings per document
    per_doc_query = text("""
        SELECT 
            document_id,
            COUNT(*) as count
        FROM chunk_embeddings
        GROUP BY document_id
        ORDER BY count DESC
    """)
    result = await session.execute(per_doc_query)
    per_document = [
        {"document_id": row.document_id, "count": row.count}
        for row in result.fetchall()
    ]

    # Check embedding dimensions - get a sample and count
    dimension_query = text("""
        SELECT embedding::text as embedding_text
        FROM chunk_embeddings
        WHERE embedding IS NOT NULL
        LIMIT 1
    """)
    try:
        result = await session.execute(dimension_query)
        row = result.fetchone()
        if row and row.embedding_text:
            # Parse embedding from pgvector text format "[1.0,2.0,3.0]"
            embedding_str = row.embedding_text.strip("[]")
            dimension = len(embedding_str.split(",")) if embedding_str else None
        else:
            dimension = None
    except Exception as e:
        # If we can't get dimension, set to None
        dimension = None

    # Sample embeddings
    sample_query = text("""
        SELECT 
            chunk_id,
            document_id,
            LEFT(content, 100) as content_preview,
            metadata,
            created_at
        FROM chunk_embeddings
        ORDER BY created_at DESC
        LIMIT 5
    """)
    result = await session.execute(sample_query)
    samples = [
        {
            "chunk_id": row.chunk_id,
            "document_id": row.document_id,
            "content_preview": row.content_preview,
            "metadata": row.metadata,
            "created_at": str(row.created_at),
        }
        for row in result.fetchall()
    ]

    return {
        "total_embeddings": total_count,
        "embedding_dimension": dimension,
        "embeddings_per_document": per_document,
        "sample_embeddings": samples,
    }


async def get_document_statistics(session: AsyncSession) -> dict[str, Any]:
    """Get statistics about documents."""
    # Total documents
    total_query = select(func.count(Document.id))
    result = await session.execute(total_query)
    total_docs = result.scalar_one()

    # Documents by status
    status_query = text("""
        SELECT 
            status,
            COUNT(*) as count
        FROM documents
        GROUP BY status
        ORDER BY count DESC
    """)
    result = await session.execute(status_query)
    by_status = [
        {"status": row.status, "count": row.count}
        for row in result.fetchall()
    ]

    # Recent documents
    recent_query = select(Document).order_by(Document.created_at.desc()).limit(5)
    result = await session.execute(recent_query)
    recent_docs = [
        {
            "id": str(doc.id),
            "filename": doc.original_filename,
            "status": doc.status.value,
            "page_count": doc.page_count,
            "created_at": str(doc.created_at),
        }
        for doc in result.scalars().all()
    ]

    return {
        "total_documents": total_docs,
        "by_status": by_status,
        "recent_documents": recent_docs,
    }


async def get_chunk_statistics(session: AsyncSession) -> dict[str, Any]:
    """Get statistics about document chunks."""
    # Total chunks
    total_query = select(func.count(DocumentChunk.id))
    result = await session.execute(total_query)
    total_chunks = result.scalar_one()

    # Chunks per document
    per_doc_query = text("""
        SELECT 
            document_id,
            COUNT(*) as count
        FROM document_chunks
        GROUP BY document_id
        ORDER BY count DESC
        LIMIT 10
    """)
    result = await session.execute(per_doc_query)
    per_document = [
        {"document_id": str(row.document_id), "count": row.count}
        for row in result.fetchall()
    ]

    # Chunks by type
    by_type_query = text("""
        SELECT 
            chunk_type,
            COUNT(*) as count
        FROM document_chunks
        WHERE chunk_type IS NOT NULL
        GROUP BY chunk_type
        ORDER BY count DESC
    """)
    result = await session.execute(by_type_query)
    by_type = [
        {"chunk_type": row.chunk_type, "count": row.count}
        for row in result.fetchall()
    ]

    return {
        "total_chunks": total_chunks,
        "chunks_per_document": per_document,
        "chunks_by_type": by_type,
    }


async def get_vector_sample(
    session: AsyncSession, chunk_id: str | None = None, limit: int = 3
) -> list[dict[str, Any]]:
    """Get a sample of vectors with their embeddings."""
    if chunk_id:
        query = text("""
            SELECT 
                chunk_id,
                document_id,
                content,
                metadata,
                embedding::text as embedding_text,
                created_at
            FROM chunk_embeddings
            WHERE chunk_id = :chunk_id
        """)
        result = await session.execute(query, {"chunk_id": chunk_id})
    else:
        query = text(f"""
            SELECT 
                chunk_id,
                document_id,
                content,
                metadata,
                embedding::text as embedding_text,
                created_at
            FROM chunk_embeddings
            ORDER BY created_at DESC
            LIMIT {limit}
        """)
        result = await session.execute(query)

    rows = result.fetchall()
    samples = []
    for row in rows:
        # Parse embedding from pgvector text format "[1.0,2.0,3.0]"
        embedding_str = row.embedding_text
        embedding = None
        if embedding_str:
            try:
                embedding = [
                    float(x) for x in embedding_str.strip("[]").split(",")
                ]
            except Exception:
                embedding = None

        samples.append(
            {
                "chunk_id": row.chunk_id,
                "document_id": row.document_id,
                "content": row.content[:200] + "..." if len(row.content) > 200 else row.content,
                "metadata": row.metadata,
                "embedding_dimension": len(embedding) if embedding else 0,
                "embedding_preview": embedding[:5] if embedding else None,  # First 5 values
                "created_at": str(row.created_at),
            }
        )

    return samples


async def main() -> None:
    """Main function to display database and vector information."""
    print("=" * 80)
    print("DATABASE AND VECTOR STORE INSPECTION")
    print("=" * 80)
    print()

    # Initialize database connection
    db_manager.init()
    
    try:
        async with db_manager.readonly_session() as session:
            # Document statistics
            print("[DOCUMENTS] DOCUMENT STATISTICS")
            print("-" * 80)
            doc_stats = await get_document_statistics(session)
            print(f"Total Documents: {doc_stats['total_documents']}")
            print("\nDocuments by Status:")
            for item in doc_stats["by_status"]:
                print(f"  - {item['status']}: {item['count']}")
            print("\nRecent Documents:")
            for doc in doc_stats["recent_documents"]:
                print(f"  - {doc['filename']} ({doc['status']}) - {doc['page_count']} pages")
            print()

            # Chunk statistics
            print("[CHUNKS] CHUNK STATISTICS")
            print("-" * 80)
            chunk_stats = await get_chunk_statistics(session)
            print(f"Total Chunks: {chunk_stats['total_chunks']}")
            print("\nChunks by Type:")
            for item in chunk_stats["chunks_by_type"]:
                print(f"  - {item['chunk_type']}: {item['count']}")
            print("\nTop Documents by Chunk Count:")
            for item in chunk_stats["chunks_per_document"][:5]:
                print(f"  - Document {item['document_id'][:8]}...: {item['count']} chunks")
            print()

            # Vector statistics
            print("[VECTORS] VECTOR EMBEDDING STATISTICS")
            print("-" * 80)
            vector_stats = await get_vector_statistics(session)
            print(f"Total Embeddings: {vector_stats['total_embeddings']}")
            print(f"Embedding Dimension: {vector_stats['embedding_dimension']}")
            print("\nEmbeddings per Document:")
            for item in vector_stats["embeddings_per_document"]:
                print(f"  - Document {item['document_id']}: {item['count']} embeddings")
            print()

            # Sample vectors
            print("[SAMPLES] SAMPLE VECTORS")
            print("-" * 80)
            samples = await get_vector_sample(session, limit=3)
            for i, sample in enumerate(samples, 1):
                print(f"\nSample {i}:")
                print(f"  Chunk ID: {sample['chunk_id']}")
                print(f"  Document ID: {sample['document_id']}")
                print(f"  Content Preview: {sample['content']}")
                print(f"  Embedding Dimension: {sample['embedding_dimension']}")
                if sample['embedding_preview']:
                    print(f"  Embedding Preview (first 5 values): {sample['embedding_preview']}")
                if sample['metadata']:
                    print(f"  Metadata: {json.dumps(sample['metadata'], indent=4)}")
                print(f"  Created At: {sample['created_at']}")
            print()

            # Check for missing embeddings
            print("[CHECK] MISSING EMBEDDINGS CHECK")
            print("-" * 80)
            missing_query = text("""
                SELECT 
                    dc.document_id,
                    COUNT(*) as chunks_without_embeddings
                FROM document_chunks dc
                LEFT JOIN chunk_embeddings ce ON dc.id::text = ce.chunk_id
                WHERE ce.chunk_id IS NULL
                GROUP BY dc.document_id
                ORDER BY chunks_without_embeddings DESC
            """)
            result = await session.execute(missing_query)
            missing = result.fetchall()
            if missing:
                print("Chunks without embeddings:")
                for row in missing:
                    print(f"  - Document {row.document_id}: {row.chunks_without_embeddings} chunks")
            else:
                print("[OK] All chunks have embeddings!")
            print()

    finally:
        await db_manager.close()

    print("=" * 80)
    print("Inspection complete!")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())

