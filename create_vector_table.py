"""Create chunk_embeddings table for pgvector."""
import asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from config import settings

async def create_vector_table():
    """Create chunk_embeddings table with pgvector."""
    engine = create_async_engine(settings.database_url)
    
    async with engine.begin() as conn:
        # Ensure pgvector extension
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        
        # Create chunk_embeddings table
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS chunk_embeddings (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                document_id VARCHAR(36) NOT NULL,
                chunk_id VARCHAR(36) UNIQUE NOT NULL,
                content TEXT NOT NULL,
                metadata JSONB,
                embedding vector(384),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
            )
        """))
        
        # Create indexes
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_chunk_embeddings_document_id 
            ON chunk_embeddings(document_id)
        """))
        
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_chunk_embeddings_chunk_id 
            ON chunk_embeddings(chunk_id)
        """))
        
        # Create vector index if it doesn't exist
        try:
            await conn.execute(text("""
                CREATE INDEX ix_chunk_embeddings_vector 
                ON chunk_embeddings 
                USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = 100)
            """))
        except Exception as e:
            if "already exists" not in str(e).lower():
                print(f"Note: Vector index may already exist: {e}")
    
    await engine.dispose()
    print("✅ chunk_embeddings table created with pgvector support!")

if __name__ == "__main__":
    asyncio.run(create_vector_table())











