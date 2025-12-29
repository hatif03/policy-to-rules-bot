"""
API routes for rule extraction.
"""

from pydantic import BaseModel, Field

from fastapi import APIRouter, BackgroundTasks, HTTPException, status

from config import get_logger
from models.rule import ExtractedRuleBase, SourceAnchorSchema
from services.document.chunker import DocumentChunk
from services.extraction.state import AmbiguityItem

logger = get_logger(__name__)
router = APIRouter(prefix="/extraction", tags=["extraction"])


class SimpleExtractRequest(BaseModel):
    """Request for simple text extraction."""

    text: str = Field(..., min_length=10, description="Text to extract rules from")
    confidence_threshold: float = Field(0.5, ge=0.0, le=1.0)


class SimpleExtractResponse(BaseModel):
    """Response from simple extraction."""

    rules: list[ExtractedRuleBase]
    processing_time_ms: float
    total_tokens: int


class AgentExtractRequest(BaseModel):
    """Request for agent-based extraction."""

    document_id: str = Field(..., description="Document ID to extract from")
    confidence_threshold: float = Field(0.5, ge=0.0, le=1.0)


class AgentExtractResponse(BaseModel):
    """Response from agent extraction."""

    document_id: str
    status: str
    rules_count: int
    ambiguities_count: int
    rules: list[ExtractedRuleBase]
    ambiguities: list[AmbiguityItem]
    processing_time_ms: float
    total_tokens: int


class ChunkInput(BaseModel):
    """Input model for a document chunk."""

    content: str
    chunk_type: str = "paragraph"
    chunk_id: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    paragraph_start: int | None = None
    paragraph_end: int | None = None


class DirectExtractRequest(BaseModel):
    """Request for direct extraction from chunks."""

    document_id: str
    chunks: list[ChunkInput]
    confidence_threshold: float = Field(0.5, ge=0.0, le=1.0)


@router.post(
    "/simple",
    response_model=SimpleExtractResponse,
    status_code=status.HTTP_200_OK,
    summary="Extract rules from text",
    description="Extract business rules from plain text using LLM.",
)
async def extract_rules_simple(request: SimpleExtractRequest) -> SimpleExtractResponse:
    """Extract rules from text using simple extractor."""
    from services.extraction.simple_extractor import SimpleRuleExtractor
    from services.llm.factory import create_llm_provider

    logger.info(
        "Simple extraction request",
        text_length=len(request.text),
        threshold=request.confidence_threshold,
    )

    try:
        llm = create_llm_provider()
        extractor = SimpleRuleExtractor(llm)

        source_anchor = SourceAnchorSchema(
            document_id="direct-input",
            chunk_ids=["user-text"],
        )

        rules = await extractor.extract_from_text(
            request.text,
            source_anchor,
        )

        # Filter by confidence
        filtered_rules = [
            r for r in rules if r.confidence_score >= request.confidence_threshold
        ]

        return SimpleExtractResponse(
            rules=filtered_rules,
            processing_time_ms=extractor._last_processing_time,
            total_tokens=extractor.total_tokens_used,
        )

    except Exception as e:
        logger.exception("Simple extraction failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Extraction failed: {str(e)}",
        )


@router.post(
    "/agent",
    response_model=AgentExtractResponse,
    status_code=status.HTTP_200_OK,
    summary="Extract rules using agent workflow",
    description="Extract rules from document chunks using LangGraph agent.",
)
async def extract_rules_agent(request: DirectExtractRequest) -> AgentExtractResponse:
    """Extract rules using LangGraph agent workflow."""
    from services.document.chunker import ChunkAnchor, DocumentChunk
    from services.extraction.agent import ExtractionAgent
    from services.llm.factory import create_llm_provider

    logger.info(
        "Agent extraction request",
        document_id=request.document_id,
        chunks=len(request.chunks),
        threshold=request.confidence_threshold,
    )

    try:
        # Convert input chunks to DocumentChunk objects
        chunks = []
        logger.info(
            "Converting input chunks to DocumentChunk objects",
            total_input_chunks=len(request.chunks),
        )
        
        for i, chunk_input in enumerate(request.chunks):
            chunk_id = chunk_input.chunk_id or f"chunk-{i}"
            anchor = ChunkAnchor(
                chunk_id=chunk_id,
                page_start=chunk_input.page_start,
                page_end=chunk_input.page_end,
                paragraph_start=chunk_input.paragraph_start,
                paragraph_end=chunk_input.paragraph_end,
            )
            chunk = DocumentChunk(
                content=chunk_input.content,
                chunk_type=chunk_input.chunk_type,
                anchor=anchor,
                chunk_index=i,
            )
            chunks.append(chunk)
            
            # Log first chunk details for debugging
            if i == 0:
                logger.debug(
                    "First chunk details",
                    chunk_id=chunk_id,
                    content_length=len(chunk_input.content),
                    content_preview=chunk_input.content[:200] + "..." if len(chunk_input.content) > 200 else chunk_input.content,
                    chunk_type=chunk_input.chunk_type,
                )

        logger.info(
            "Created DocumentChunk objects",
            total_chunks=len(chunks),
            document_id=request.document_id,
        )

        llm = create_llm_provider()
        agent = ExtractionAgent(llm)

        logger.info(
            "Starting agent extraction",
            document_id=request.document_id,
            chunks=len(chunks),
            confidence_threshold=request.confidence_threshold,
        )

        state = await agent.extract(
            document_id=request.document_id,
            chunks=chunks,
            confidence_threshold=request.confidence_threshold,
        )
        
        logger.info(
            "Agent extraction completed",
            document_id=request.document_id,
            rules_extracted=len(state.extracted_rules),
            total_tokens=state.total_tokens,
            status=state.status,
        )

        return AgentExtractResponse(
            document_id=state.document_id,
            status=state.status,
            rules_count=len(state.extracted_rules),
            ambiguities_count=len(state.ambiguities),
            rules=state.extracted_rules,
            ambiguities=state.ambiguities,
            processing_time_ms=state.processing_time_ms,
            total_tokens=state.total_tokens,
        )

    except Exception as e:
        logger.exception("Agent extraction failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent extraction failed: {str(e)}",
        )
