"""Add chunk_embeddings table for vector storage

Revision ID: 20241225_000002
Revises: 20241225_000001
Create Date: 2024-12-25 00:00:02.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '20241225_000002'
down_revision: Union[str, None] = '20241225_000001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create chunk_embeddings table for vector storage
    op.create_table(
        'chunk_embeddings',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('document_id', sa.String(36), nullable=False),
        sa.Column('chunk_id', sa.String(36), unique=True, nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('metadata', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    
    # Add vector column with specified dimension (384 for all-MiniLM-L6-v2)
    op.execute('ALTER TABLE chunk_embeddings ADD COLUMN embedding vector(384)')
    
    # Create indexes
    op.create_index('ix_chunk_embeddings_document_id', 'chunk_embeddings', ['document_id'])
    op.create_index('ix_chunk_embeddings_chunk_id', 'chunk_embeddings', ['chunk_id'])
    
    # Create vector index for similarity search (IVFFlat for balanced performance)
    # Note: For production, consider HNSW index for better query performance
    op.execute('''
        CREATE INDEX ix_chunk_embeddings_vector 
        ON chunk_embeddings 
        USING ivfflat (embedding vector_cosine_ops)
        WITH (lists = 100)
    ''')


def downgrade() -> None:
    op.drop_index('ix_chunk_embeddings_vector', 'chunk_embeddings')
    op.drop_index('ix_chunk_embeddings_chunk_id', 'chunk_embeddings')
    op.drop_index('ix_chunk_embeddings_document_id', 'chunk_embeddings')
    op.drop_table('chunk_embeddings')

