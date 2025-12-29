"""
Document processing service for automatic parsing, chunking, embedding, and rule extraction.
Implements the full document processing pipeline as per PRD requirements.
"""

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings, get_logger
from database.connection import db_manager
from database.models import (
    Document,
    DocumentChunk as DocumentChunkModel,
    DocumentStatus,
    ExtractedRule,
    ProcessingJob,
    JobStatus,
)
from services.document.chunker import DocumentChunker, DocumentChunk
from services.rag.pipeline import RAGPipeline
from services.document.parser_factory import get_parser_factory
from services.storage.minio_client import get_minio_client
from services.storage.embeddings import get_embedding_service
from services.storage.vector_store import get_vector_store
from services.llm.factory import get_llm_provider
from services.extraction.agent import ExtractionAgent
from models.rule import SourceAnchorSchema

logger = get_logger(__name__)


class DocumentProcessor:
    """
    Automatic document processing service.
    
    Implements the full pipeline:
    1. Fetch document from storage
    2. Parse document (PDF/DOCX/HTML)
    3. Chunk document semantically
    4. Generate embeddings for chunks
    5. Store embeddings in pgvector
    6. Extract business rules using LLM
    7. Store extracted rules in database
    8. Update document status throughout
    """

    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        use_mock_embeddings: bool = False,
    ) -> None:
        """
        Initialize the document processor.

        Args:
            chunk_size: Target chunk size in characters
            chunk_overlap: Overlap between chunks
            use_mock_embeddings: Use mock embeddings for testing
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.use_mock_embeddings = use_mock_embeddings
        
        self._parser_factory = get_parser_factory()
        self._chunker = DocumentChunker(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        self._minio_client = get_minio_client()
        self._embedding_service = get_embedding_service(use_mock=use_mock_embeddings)
        self._vector_store = get_vector_store()
        
        # Initialize RAG pipeline for advanced chunking and retrieval
        self._rag_pipeline = RAGPipeline()

    async def process_document(self, document_id: str | uuid.UUID) -> dict[str, Any]:
        """
        Process a document through the full pipeline.

        Args:
            document_id: Document UUID to process

        Returns:
            Processing result with statistics
        """
        document_id_str = str(document_id)
        result = {
            "document_id": document_id_str,
            "success": False,
            "status": None,
            "chunks_created": 0,
            "embeddings_stored": 0,
            "rules_extracted": 0,
            "error": None,
        }

        async with db_manager.session() as session:
            try:
                # Fetch document
                doc = await self._get_document(session, document_id_str)
                if not doc:
                    result["error"] = "Document not found"
                    return result

                # Create processing job
                job = ProcessingJob(
                    id=uuid.uuid4(),
                    document_id=doc.id,
                    status=JobStatus.running,
                    progress=0.0,
                    current_step="Initializing",
                    started_at=datetime.now(timezone.utc),
                )
                session.add(job)
                await session.commit()

                logger.info(
                    "Starting document processing",
                    document_id=document_id_str,
                    job_id=str(job.id),
                    filename=doc.original_filename,
                    format=doc.format.value,
                )

                # Step 1: Update status to PARSING
                await self._update_status(session, doc, DocumentStatus.PARSING)
                await self._update_job(session, job, progress=0.1, step="Parsing document")

                # Step 2: Fetch content from MinIO
                content = await self._fetch_document_content(doc)
                
                # Step 3: Parse document
                parsed_doc = self._parse_document(doc, content)
                
                # Update page count
                doc.page_count = parsed_doc.page_count
                await session.commit()

                # Step 4: Update status to EXTRACTING and create chunks
                await self._update_status(session, doc, DocumentStatus.EXTRACTING)
                await self._update_job(session, job, progress=0.3, step="Chunking document")
                
                # Step 5: Chunk document (using RAG pipeline for semantic chunking if enabled)
                chunks = self._chunk_document(parsed_doc, document_id_str)
                result["chunks_created"] = len(chunks)

                if chunks:
                    # Step 6: Save chunks to database
                    await self._save_chunks(session, doc, chunks)

                    # Step 7: Generate embeddings
                    await self._update_job(session, job, progress=0.5, step="Generating embeddings")
                    embeddings = self._generate_embeddings(chunks)
                    
                    # Step 8: Store embeddings in pgvector
                    await self._store_embeddings(session, document_id_str, chunks, embeddings)
                    result["embeddings_stored"] = len(embeddings)
                    await self._update_job(session, job, progress=0.7, step="Extracting rules")

                    # Step 9: Extract rules using ExtractionAgent (LangGraph-based)
                    try:
                        rules = await self._extract_rules(chunks, document_id_str)
                        result["rules_extracted"] = len(rules)

                        # Step 10: Save extracted rules
                        if rules:
                            await self._save_rules(session, doc, rules)
                    except Exception as e:
                        logger.warning(
                            "Rule extraction failed (continuing)",
                            document_id=document_id_str,
                            error=str(e),
                        )
                        # Don't fail the whole process if rule extraction fails

                # Step 11: Update status to EXTRACTED or COMPLETED
                final_status = DocumentStatus.EXTRACTED if result["rules_extracted"] > 0 else DocumentStatus.PARSED
                await self._update_status(session, doc, final_status)
                await self._update_job(
                    session,
                    job,
                    status=JobStatus.completed,
                    progress=1.0,
                    step="Completed",
                    completed_at=datetime.now(timezone.utc),
                )

                result["success"] = True
                result["status"] = final_status.value

                logger.info(
                    "Document processing completed",
                    document_id=document_id_str,
                    chunks=result["chunks_created"],
                    embeddings=result["embeddings_stored"],
                    rules=result["rules_extracted"],
                    status=final_status.value,
                )

                return result

            except Exception as e:
                logger.exception(
                    "Document processing failed",
                    document_id=document_id_str,
                    error=str(e),
                )
                
                # Update status to FAILED
                try:
                    doc = await self._get_document(session, document_id_str)
                    if doc:
                        doc.status = DocumentStatus.FAILED
                        doc.error_message = str(e)
                        
                        # Update job status
                        job_result = await session.execute(
                            select(ProcessingJob)
                            .where(ProcessingJob.document_id == doc.id)
                            .order_by(ProcessingJob.created_at.desc())
                            .limit(1)
                        )
                        job = job_result.scalar_one_or_none()
                        if job:
                            await self._update_job(
                                session,
                                job,
                                status=JobStatus.failed,
                                error=str(e),
                                completed_at=datetime.now(timezone.utc),
                            )
                        
                        await session.commit()
                except Exception:
                    pass

                result["error"] = str(e)
                result["status"] = DocumentStatus.FAILED.value
                return result

    async def _get_document(
        self,
        session: AsyncSession,
        document_id: str,
    ) -> Document | None:
        """Fetch document from database."""
        result = await session.execute(
            select(Document).where(Document.id == uuid.UUID(document_id))
        )
        return result.scalar_one_or_none()

    async def _update_status(
        self,
        session: AsyncSession,
        document: Document,
        status: DocumentStatus,
    ) -> None:
        """Update document status."""
        document.status = status
        document.updated_at = datetime.now(timezone.utc)
        await session.commit()
        
        logger.debug(
            "Document status updated",
            document_id=str(document.id),
            status=status.value,
        )

    async def _update_job(
        self,
        session: AsyncSession,
        job: ProcessingJob,
        status: JobStatus | None = None,
        progress: float | None = None,
        step: str | None = None,
        error: str | None = None,
        completed_at: datetime | None = None,
    ) -> None:
        """Update processing job status."""
        if status is not None:
            job.status = status
        if progress is not None:
            job.progress = progress
        if step is not None:
            job.current_step = step
        if error is not None:
            job.error = error
        if completed_at is not None:
            job.completed_at = completed_at
        
        job.updated_at = datetime.now(timezone.utc)
        await session.commit()
        
        logger.debug(
            "Processing job updated",
            job_id=str(job.id),
            status=job.status.value if status else "unchanged",
            progress=job.progress,
        )

    async def _fetch_document_content(self, document: Document) -> bytes:
        """Fetch document content from MinIO."""
        content = self._minio_client.download_document(document.storage_path)
        
        logger.debug(
            "Document content fetched",
            document_id=str(document.id),
            size=len(content),
        )
        
        return content

    def _parse_document(self, document: Document, content: bytes) -> Any:
        """Parse document content."""
        parsed = self._parser_factory.parse(
            content=content,
            format=document.format,
            filename=document.original_filename,
        )
        
        logger.debug(
            "Document parsed",
            document_id=str(document.id),
            elements=len(parsed.elements),
            tables=len(parsed.tables),
            pages=parsed.page_count,
        )
        
        return parsed

    def _chunk_document(self, parsed_doc: Any, document_id: str) -> list[DocumentChunk]:
        """Chunk parsed document using RAG pipeline (semantic chunking if enabled)."""
        # Use RAG pipeline which handles semantic vs regular chunking
        chunks = self._rag_pipeline.chunk_document(parsed_doc, document_id)
        
        logger.debug(
            "Document chunked",
            document_id=document_id,
            chunks=len(chunks),
            semantic_chunking=self._rag_pipeline.use_semantic_chunking,
        )
        
        return chunks

    async def _save_chunks(
        self,
        session: AsyncSession,
        document: Document,
        chunks: list[DocumentChunk],
    ) -> None:
        """Save document chunks to database."""
        for chunk in chunks:
            db_chunk = DocumentChunkModel(
                document_id=document.id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                content_hash=chunk.content_hash,
                chunk_type=chunk.chunk_type,
                page_start=chunk.anchor.page_start,
                page_end=chunk.anchor.page_end,
                paragraph_start=chunk.anchor.paragraph_start,
                paragraph_end=chunk.anchor.paragraph_end,
                table_index=chunk.anchor.table_index,
                token_count=chunk.token_count,
                anchor_metadata={
                    "anchor": chunk.anchor.to_dict(),
                    **chunk.metadata,
                },
            )
            session.add(db_chunk)

        await session.commit()
        
        logger.debug(
            "Chunks saved to database",
            document_id=str(document.id),
            count=len(chunks),
        )

    def _generate_embeddings(self, chunks: list[DocumentChunk]) -> list[list[float]]:
        """Generate embeddings for chunks."""
        embeddings = self._embedding_service.embed_chunks(chunks)
        
        logger.debug(
            "Embeddings generated",
            chunks=len(chunks),
            dimension=len(embeddings[0]) if embeddings else 0,
        )
        
        return embeddings

    async def _store_embeddings(
        self,
        session: AsyncSession,
        document_id: str,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> None:
        """Store embeddings in pgvector."""
        await self._vector_store.store_embeddings_batch(
            session=session,
            document_id=document_id,
            chunks=chunks,
            embeddings=embeddings,
        )
        
        logger.debug(
            "Embeddings stored in pgvector",
            document_id=document_id,
            count=len(embeddings),
        )

    async def _extract_rules(
        self, 
        chunks: list[DocumentChunk], 
        document_id: str
    ) -> list[Any]:
        """Extract rules from chunks using ExtractionAgent (LangGraph-based)."""
        if not chunks:
            logger.warning("No chunks available for rule extraction")
            return []
            
        try:
            llm = get_llm_provider()
            logger.info(
                "Starting rule extraction with ExtractionAgent",
                total_chunks=len(chunks),
                document_id=document_id,
                llm_provider=llm.provider_name if hasattr(llm, 'provider_name') else 'unknown',
            )
            
            # Use ExtractionAgent instead of SimpleRuleExtractor
            # This processes ALL chunks (no limit) with multi-step workflow
            agent = ExtractionAgent(
                llm_provider=llm,
                max_tokens=4096,
                temperature=0.1,
            )
            
            # Run the agent workflow - processes all chunks
            extraction_state = await agent.run(
                document_id=document_id,
                chunks=chunks,
                confidence_threshold=0.5,
            )
            
            rules = extraction_state.extracted_rules
            
            logger.info(
                "Rules extracted via ExtractionAgent",
                chunks_processed=extraction_state.current_chunk_index,
                total_chunks=len(chunks),
                rules_found=len(rules),
                ambiguities=len(extraction_state.ambiguities),
                processing_time_ms=round(extraction_state.processing_time_ms, 2),
                rule_names=[r.name for r in rules[:5]] if rules else [],
            )
            
            if not rules:
                logger.warning(
                    "No rules extracted from chunks",
                    chunks_processed=extraction_state.current_chunk_index,
                    total_chunks=len(chunks),
                    hint="Check LLM provider configuration and chunk content",
                )
            
            return rules
        except Exception as e:
            logger.exception("Rule extraction failed", error=str(e), error_type=type(e).__name__)
            return []

    async def _save_rules(
        self,
        session: AsyncSession,
        document: Document,
        rules: list[Any],
    ) -> None:
        """Save extracted rules to database."""
        for rule in rules:
            db_rule = ExtractedRule(
                document_id=document.id,
                name=rule.name,
                description=rule.description,
                rule_type="business",  # Default type
                inputs=[inp.model_dump() for inp in rule.inputs],
                outputs=[out.model_dump() for out in rule.outputs],
                conditions=[cond.model_dump() for cond in rule.conditions] if rule.conditions else [],
                calculations=[calc.model_dump() for calc in rule.calculations] if rule.calculations else [],
                confidence_score=rule.confidence_score,
                source_anchors=[anchor.model_dump() for anchor in rule.source_anchors] if rule.source_anchors else [],
            )
            session.add(db_rule)

        await session.commit()
        
        logger.debug(
            "Rules saved to database",
            document_id=str(document.id),
            count=len(rules),
        )


# Global processor instance
_processor: DocumentProcessor | None = None


def get_document_processor(use_mock_embeddings: bool = False) -> DocumentProcessor:
    """Get the global document processor instance."""
    global _processor
    if _processor is None:
        _processor = DocumentProcessor(use_mock_embeddings=use_mock_embeddings)
    return _processor


async def process_document_task(document_id: str) -> dict[str, Any]:
    """
    Background task to process a document.
    
    This function is designed to be called from FastAPI BackgroundTasks.
    FastAPI's BackgroundTasks supports async functions and will await them.
    
    Args:
        document_id: Document UUID to process
        
    Returns:
        Processing result
    """
    try:
        logger.info(
            "Background processing task started",
            document_id=document_id,
        )
        processor = get_document_processor()
        result = await processor.process_document(document_id)
        logger.info(
            "Background processing task completed",
            document_id=document_id,
            success=result.get("success", False),
        )
        return result
    except Exception as e:
        logger.exception(
            "Background processing task failed",
            document_id=document_id,
            error=str(e),
            error_type=type(e).__name__,
        )
        # Re-raise to ensure FastAPI logs the error
        raise

