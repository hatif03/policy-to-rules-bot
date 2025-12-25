"""Initial schema with all core tables

Revision ID: 20241225_000001
Revises: 
Create Date: 2024-12-25 00:00:01.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '20241225_000001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Enable pgvector extension
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')
    
    # Create enum types
    op.execute("""
        CREATE TYPE documentstatus AS ENUM (
            'uploaded', 'scanning', 'scan_failed', 'parsing', 'parsed',
            'extracting', 'extracted', 'generating', 'completed', 'failed'
        )
    """)
    op.execute("CREATE TYPE documentformat AS ENUM ('pdf', 'docx', 'html')")
    op.execute("""
        CREATE TYPE ambiguitytype AS ENUM (
            'undefined_variable', 'vague_quantifier', 'missing_threshold',
            'conflicting_statements', 'temporal_gap', 'broken_cross_ref',
            'table_text_mismatch', 'unit_ambiguity', 'data_lineage_unknown'
        )
    """)
    op.execute("CREATE TYPE ambiguitystatus AS ENUM ('pending', 'resolved', 'deferred', 'wont_fix')")
    op.execute("CREATE TYPE artifacttype AS ENUM ('dmn', 'drools')")
    op.execute("CREATE TYPE testcasestatus AS ENUM ('active', 'deprecated')")
    op.execute("CREATE TYPE userrole AS ENUM ('admin', 'author', 'reviewer', 'viewer', 'auditor')")
    
    # Create users table
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('email', sa.String(255), unique=True, nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('role', postgresql.ENUM('admin', 'author', 'reviewer', 'viewer', 'auditor', name='userrole', create_type=False), nullable=False, server_default='viewer'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('external_id', sa.String(255), nullable=True),
        sa.Column('metadata', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_users_email', 'users', ['email'])
    op.create_index('ix_users_external_id', 'users', ['external_id'])
    
    # Create documents table
    op.create_table(
        'documents',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('original_filename', sa.String(255), nullable=False),
        sa.Column('format', postgresql.ENUM('pdf', 'docx', 'html', name='documentformat', create_type=False), nullable=False),
        sa.Column('status', postgresql.ENUM('uploaded', 'scanning', 'scan_failed', 'parsing', 'parsed', 'extracting', 'extracted', 'generating', 'completed', 'failed', name='documentstatus', create_type=False), nullable=False, server_default='uploaded'),
        sa.Column('file_size', sa.Integer(), nullable=False),
        sa.Column('content_hash', sa.String(64), nullable=False),
        sa.Column('storage_path', sa.String(512), nullable=False),
        sa.Column('page_count', sa.Integer(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(), nullable=True),
        sa.Column('uploaded_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_documents_status', 'documents', ['status'])
    op.create_index('ix_documents_content_hash', 'documents', ['content_hash'])
    op.create_index('ix_documents_uploaded_by', 'documents', ['uploaded_by'])
    op.create_index('ix_documents_created_at', 'documents', ['created_at'])
    
    # Create document_chunks table
    op.create_table(
        'document_chunks',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('chunk_index', sa.Integer(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('content_hash', sa.String(64), nullable=False),
        sa.Column('page_start', sa.Integer(), nullable=True),
        sa.Column('page_end', sa.Integer(), nullable=True),
        sa.Column('paragraph_start', sa.Integer(), nullable=True),
        sa.Column('paragraph_end', sa.Integer(), nullable=True),
        sa.Column('table_index', sa.Integer(), nullable=True),
        sa.Column('anchor_metadata', postgresql.JSONB(), nullable=True),
        sa.Column('chunk_type', sa.String(50), nullable=True),
        sa.Column('token_count', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_document_chunks_document_id', 'document_chunks', ['document_id'])
    op.create_index('ix_document_chunks_chunk_index', 'document_chunks', ['document_id', 'chunk_index'])
    op.create_unique_constraint('uq_document_chunk_index', 'document_chunks', ['document_id', 'chunk_index'])
    
    # Create extracted_rules table
    op.create_table(
        'extracted_rules',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('rule_index', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('inputs', postgresql.JSONB(), nullable=False),
        sa.Column('outputs', postgresql.JSONB(), nullable=False),
        sa.Column('calculations', postgresql.JSONB(), nullable=True),
        sa.Column('conditions', postgresql.JSONB(), nullable=True),
        sa.Column('source_anchors', postgresql.JSONB(), nullable=False),
        sa.Column('confidence_score', sa.Float(), nullable=True),
        sa.Column('extraction_metadata', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_extracted_rules_document_id', 'extracted_rules', ['document_id'])
    op.create_unique_constraint('uq_document_rule_index', 'extracted_rules', ['document_id', 'rule_index'])
    
    # Create ambiguity_items table
    op.create_table(
        'ambiguity_items',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('ambiguity_type', postgresql.ENUM('undefined_variable', 'vague_quantifier', 'missing_threshold', 'conflicting_statements', 'temporal_gap', 'broken_cross_ref', 'table_text_mismatch', 'unit_ambiguity', 'data_lineage_unknown', name='ambiguitytype', create_type=False), nullable=False),
        sa.Column('status', postgresql.ENUM('pending', 'resolved', 'deferred', 'wont_fix', name='ambiguitystatus', create_type=False), nullable=False, server_default='pending'),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('affected_text', sa.Text(), nullable=False),
        sa.Column('suggested_question', sa.Text(), nullable=False),
        sa.Column('suggested_choices', postgresql.JSONB(), nullable=True),
        sa.Column('input_type', sa.String(50), nullable=False),
        sa.Column('source_anchors', postgresql.JSONB(), nullable=False),
        sa.Column('resolution', sa.Text(), nullable=True),
        sa.Column('resolved_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('confidence_score', sa.Float(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_ambiguity_items_document_id', 'ambiguity_items', ['document_id'])
    op.create_index('ix_ambiguity_items_status', 'ambiguity_items', ['status'])
    op.create_index('ix_ambiguity_items_type', 'ambiguity_items', ['ambiguity_type'])
    
    # Create artifacts table
    op.create_table(
        'artifacts',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('artifact_type', postgresql.ENUM('dmn', 'drools', name='artifacttype', create_type=False), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('storage_path', sa.String(512), nullable=False),
        sa.Column('content_hash', sa.String(64), nullable=False),
        sa.Column('file_size', sa.Integer(), nullable=False),
        sa.Column('is_valid', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('validation_errors', postgresql.JSONB(), nullable=True),
        sa.Column('generation_metadata', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
    )
    op.create_index('ix_artifacts_document_id', 'artifacts', ['document_id'])
    op.create_index('ix_artifacts_type', 'artifacts', ['artifact_type'])
    op.create_unique_constraint('uq_document_artifact_version', 'artifacts', ['document_id', 'artifact_type', 'version'])
    
    # Create test_cases table
    op.create_table(
        'test_cases',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('artifact_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('artifacts.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('status', postgresql.ENUM('active', 'deprecated', name='testcasestatus', create_type=False), nullable=False, server_default='active'),
        sa.Column('inputs', postgresql.JSONB(), nullable=False),
        sa.Column('expected_outputs', postgresql.JSONB(), nullable=False),
        sa.Column('tags', postgresql.JSONB(), nullable=True),
        sa.Column('source_rule_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('extracted_rules.id'), nullable=True),
        sa.Column('source_type', sa.String(50), nullable=False, server_default='manual'),
        sa.Column('metadata', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_test_cases_artifact_id', 'test_cases', ['artifact_id'])
    op.create_index('ix_test_cases_status', 'test_cases', ['status'])
    
    # Create simulation_results table
    op.create_table(
        'simulation_results',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('test_case_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('test_cases.id', ondelete='CASCADE'), nullable=False),
        sa.Column('artifact_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('artifacts.id', ondelete='CASCADE'), nullable=False),
        sa.Column('passed', sa.Boolean(), nullable=False),
        sa.Column('actual_outputs', postgresql.JSONB(), nullable=False),
        sa.Column('execution_time_ms', sa.Float(), nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('execution_metadata', postgresql.JSONB(), nullable=True),
        sa.Column('executed_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('executed_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
    )
    op.create_index('ix_simulation_results_test_case_id', 'simulation_results', ['test_case_id'])
    op.create_index('ix_simulation_results_artifact_id', 'simulation_results', ['artifact_id'])
    op.create_index('ix_simulation_results_executed_at', 'simulation_results', ['executed_at'])
    
    # Create audit_logs table
    op.create_table(
        'audit_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('event_type', sa.String(100), nullable=False),
        sa.Column('action', sa.String(100), nullable=False),
        sa.Column('resource_type', sa.String(100), nullable=True),
        sa.Column('resource_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('session_id', sa.String(255), nullable=True),
        sa.Column('ip_address', sa.String(45), nullable=True),
        sa.Column('user_agent', sa.String(512), nullable=True),
        sa.Column('old_value', postgresql.JSONB(), nullable=True),
        sa.Column('new_value', postgresql.JSONB(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(), nullable=True),
        sa.Column('correlation_id', sa.String(255), nullable=True),
        sa.Column('outcome', sa.String(50), nullable=False, server_default='success'),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('previous_hash', sa.String(64), nullable=True),
        sa.Column('event_hash', sa.String(64), nullable=False),
    )
    op.create_index('ix_audit_logs_event_type', 'audit_logs', ['event_type'])
    op.create_index('ix_audit_logs_action', 'audit_logs', ['action'])
    op.create_index('ix_audit_logs_resource', 'audit_logs', ['resource_type', 'resource_id'])
    op.create_index('ix_audit_logs_user_id', 'audit_logs', ['user_id'])
    op.create_index('ix_audit_logs_timestamp', 'audit_logs', ['timestamp'])
    op.create_index('ix_audit_logs_correlation_id', 'audit_logs', ['correlation_id'])


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('audit_logs')
    op.drop_table('simulation_results')
    op.drop_table('test_cases')
    op.drop_table('artifacts')
    op.drop_table('ambiguity_items')
    op.drop_table('extracted_rules')
    op.drop_table('document_chunks')
    op.drop_table('documents')
    op.drop_table('users')
    
    # Drop enum types
    op.execute('DROP TYPE IF EXISTS userrole')
    op.execute('DROP TYPE IF EXISTS testcasestatus')
    op.execute('DROP TYPE IF EXISTS artifacttype')
    op.execute('DROP TYPE IF EXISTS ambiguitystatus')
    op.execute('DROP TYPE IF EXISTS ambiguitytype')
    op.execute('DROP TYPE IF EXISTS documentformat')
    op.execute('DROP TYPE IF EXISTS documentstatus')
    
    # Drop extension
    op.execute('DROP EXTENSION IF EXISTS vector')

