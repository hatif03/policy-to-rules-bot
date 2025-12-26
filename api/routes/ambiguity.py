"""
API routes for ambiguity detection and resolution.
"""

from pydantic import BaseModel, Field

from fastapi import APIRouter, HTTPException, status

from datetime import datetime

from fastapi.responses import Response

from config import get_logger
from models.ambiguity import (
    AmbiguityDetection,
    AmbiguityResolution,
)
from services.reports.exporter import ReportExporter

logger = get_logger(__name__)
router = APIRouter(prefix="/ambiguity", tags=["ambiguity"])


class DetectAmbiguitiesRequest(BaseModel):
    """Request to detect ambiguities in text."""

    text: str = Field(..., min_length=10, description="Text to analyze")
    use_llm: bool = Field(True, description="Whether to use LLM analysis")


class DetectAmbiguitiesResponse(BaseModel):
    """Response from ambiguity detection."""

    ambiguities: list[AmbiguityDetection]
    count: int
    processing_time_ms: float


class GenerateQuestionsRequest(BaseModel):
    """Request to generate questions for ambiguities."""

    ambiguities: list[AmbiguityDetection]
    use_llm: bool = Field(False, description="Use LLM for enhanced questions")
    prioritize_by_severity: bool = Field(True, description="Sort by severity")


class GeneratedQuestionSchema(BaseModel):
    """Schema for a generated question."""

    ambiguity_id: str
    question: str
    context: str
    expected_format: str
    input_type: str
    options: list[dict] = Field(default_factory=list)


class GenerateQuestionsResponse(BaseModel):
    """Response from question generation."""

    questions: list[GeneratedQuestionSchema]
    count: int


class ResolveAmbiguityRequest(BaseModel):
    """Request to resolve an ambiguity."""

    ambiguity_id: str
    resolution_value: str
    resolution_notes: str | None = None
    resolved_by: str | None = None


class ResolveAmbiguityResponse(BaseModel):
    """Response from ambiguity resolution."""

    resolution: AmbiguityResolution
    success: bool


@router.post(
    "/detect",
    response_model=DetectAmbiguitiesResponse,
    status_code=status.HTTP_200_OK,
    summary="Detect ambiguities in text",
    description="Analyze text for policy ambiguities using pattern matching and LLM.",
)
async def detect_ambiguities(request: DetectAmbiguitiesRequest) -> DetectAmbiguitiesResponse:
    """Detect ambiguities in the provided text."""
    import time

    from services.ambiguity.detector import AmbiguityDetector
    from services.llm.factory import create_llm_provider

    logger.info(
        "Ambiguity detection request",
        text_length=len(request.text),
        use_llm=request.use_llm,
    )

    start_time = time.perf_counter()

    try:
        llm = create_llm_provider() if request.use_llm else None
        detector = AmbiguityDetector(llm_provider=llm)

        ambiguities = await detector.detect_in_text(
            text=request.text,
            use_llm=request.use_llm,
        )

        processing_time = (time.perf_counter() - start_time) * 1000

        return DetectAmbiguitiesResponse(
            ambiguities=ambiguities,
            count=len(ambiguities),
            processing_time_ms=round(processing_time, 2),
        )

    except Exception as e:
        logger.exception("Ambiguity detection failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ambiguity detection failed: {str(e)}",
        )


@router.post(
    "/questions/generate",
    response_model=GenerateQuestionsResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate clarifying questions",
    description="Generate questions for SME to resolve ambiguities.",
)
async def generate_questions(request: GenerateQuestionsRequest) -> GenerateQuestionsResponse:
    """Generate clarifying questions for detected ambiguities."""
    from services.ambiguity.question_generator import QuestionGenerator
    from services.llm.factory import create_llm_provider

    logger.info(
        "Question generation request",
        ambiguity_count=len(request.ambiguities),
        use_llm=request.use_llm,
    )

    try:
        llm = create_llm_provider() if request.use_llm else None
        generator = QuestionGenerator(llm_provider=llm)

        if request.use_llm:
            questions = await generator.generate_batch_with_llm(
                request.ambiguities,
                prioritize_by_severity=request.prioritize_by_severity,
            )
        else:
            questions = generator.generate_batch(
                request.ambiguities,
                prioritize_by_severity=request.prioritize_by_severity,
            )

        return GenerateQuestionsResponse(
            questions=[
                GeneratedQuestionSchema(
                    ambiguity_id=q.ambiguity_id,
                    question=q.question,
                    context=q.context,
                    expected_format=q.expected_format,
                    input_type=q.input_type.value,
                    options=[
                        {"value": o.value, "label": o.label, "description": o.description}
                        for o in q.options
                    ],
                )
                for q in questions
            ],
            count=len(questions),
        )

    except Exception as e:
        logger.exception("Question generation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Question generation failed: {str(e)}",
        )


@router.post(
    "/resolve",
    response_model=ResolveAmbiguityResponse,
    status_code=status.HTTP_200_OK,
    summary="Resolve an ambiguity",
    description="Submit a resolution for a detected ambiguity.",
)
async def resolve_ambiguity(request: ResolveAmbiguityRequest) -> ResolveAmbiguityResponse:
    """Submit a resolution for an ambiguity."""
    from datetime import datetime, timezone

    logger.info(
        "Ambiguity resolution request",
        ambiguity_id=request.ambiguity_id,
    )

    try:
        resolution = AmbiguityResolution(
            ambiguity_id=request.ambiguity_id,
            resolved_by=request.resolved_by,
            resolution_value=request.resolution_value,
            resolution_notes=request.resolution_notes,
            resolution_timestamp=datetime.now(timezone.utc).isoformat(),
        )

        # In a full implementation, this would:
        # 1. Store the resolution in the database
        # 2. Update the related rules with resolved values
        # 3. Re-run rule extraction if needed

        return ResolveAmbiguityResponse(
            resolution=resolution,
            success=True,
        )

    except Exception as e:
        logger.exception("Ambiguity resolution failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Resolution failed: {str(e)}",
        )


class ExportAmbiguitiesRequest(BaseModel):
    """Request to export ambiguities."""

    ambiguities: list[AmbiguityDetection]
    format: str = Field("csv", description="Export format: csv or pdf")
    include_resolved: bool = Field(False, description="Include resolved ambiguities")


@router.post(
    "/export",
    status_code=status.HTTP_200_OK,
    summary="Export ambiguity report",
    description="Export ambiguity detection report as CSV or PDF.",
    response_class=Response,
)
async def export_ambiguities(request: ExportAmbiguitiesRequest) -> Response:
    """Export ambiguities as CSV or PDF."""
    logger.info(
        "Ambiguity export request",
        format=request.format,
        count=len(request.ambiguities),
    )

    try:
        exporter = ReportExporter()

        if request.format.lower() == "csv":
            content = exporter.export_ambiguity_csv(
                ambiguities=request.ambiguities,
                include_resolved=request.include_resolved,
            )
            return Response(
                content=content,
                media_type="text/csv",
                headers={
                    "Content-Disposition": f"attachment; filename=ambiguities_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                },
            )
        elif request.format.lower() == "pdf":
            pdf_bytes = exporter.export_ambiguity_pdf(
                ambiguities=request.ambiguities,
                include_resolved=request.include_resolved,
            )
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": f"attachment; filename=ambiguities_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
                },
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported format: {request.format}. Use 'csv' or 'pdf'",
            )

    except Exception as e:
        logger.exception("Ambiguity export failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Export failed: {str(e)}",
        )

