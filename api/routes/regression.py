"""
API routes for regression testing and versioning.
"""

from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from config import get_logger
from models.rule import ExtractedRuleBase
from services.regression.versioning import RuleVersionManager

router = APIRouter(prefix="/regression", tags=["regression"])
logger = get_logger(__name__)

# Global version manager (in production, use database)
_version_manager = RuleVersionManager()


class CreateVersionRequest(BaseModel):
    """Request to create a new rule version."""

    rules: list[ExtractedRuleBase]
    version_id: str | None = Field(None, description="Optional version ID")
    metadata: dict[str, Any] | None = Field(None, description="Optional metadata")


class CreateVersionResponse(BaseModel):
    """Response from version creation."""

    version_id: str
    timestamp: str
    rule_count: int


class CompareVersionsRequest(BaseModel):
    """Request to compare two versions."""

    version1_id: str
    version2_id: str
    format: str = Field("json", description="Output format: json, markdown, csv")


class CompareVersionsResponse(BaseModel):
    """Response from version comparison."""

    diff: dict[str, Any]
    report: str | None = None


@router.post(
    "/version",
    response_model=CreateVersionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create rule version",
    description="Create a new version of rules for regression testing.",
)
async def create_version(request: CreateVersionRequest) -> CreateVersionResponse:
    """Create a new rule version."""
    try:
        version = _version_manager.create_version(
            rules=request.rules,
            version_id=request.version_id,
            metadata=request.metadata,
        )

        return CreateVersionResponse(
            version_id=version.version_id,
            timestamp=version.timestamp.isoformat(),
            rule_count=len(version.rules),
        )

    except Exception as e:
        logger.exception("Version creation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Version creation failed: {str(e)}",
        )


@router.get(
    "/versions",
    response_model=list[dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="List versions",
    description="List all rule versions.",
)
async def list_versions() -> list[dict[str, Any]]:
    """List all rule versions."""
    try:
        versions = _version_manager.list_versions()
        return [
            {
                "version_id": v.version_id,
                "timestamp": v.timestamp.isoformat(),
                "rule_count": len(v.rules),
                "metadata": v.metadata,
            }
            for v in versions
        ]

    except Exception as e:
        logger.exception("Failed to list versions", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list versions: {str(e)}",
        )


@router.post(
    "/compare",
    response_model=CompareVersionsResponse,
    status_code=status.HTTP_200_OK,
    summary="Compare versions",
    description="Compare two rule versions and generate a diff report.",
)
async def compare_versions(request: CompareVersionsRequest) -> CompareVersionsResponse:
    """Compare two rule versions."""
    try:
        diff = _version_manager.compare_versions(
            version1_id=request.version1_id,
            version2_id=request.version2_id,
        )

        report = _version_manager.generate_diff_report(
            version1_id=request.version1_id,
            version2_id=request.version2_id,
            format=request.format,
        )

        return CompareVersionsResponse(
            diff=diff,
            report=report,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.exception("Version comparison failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Version comparison failed: {str(e)}",
        )


@router.get(
    "/version/{version_id}",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Get version",
    description="Get details of a specific version.",
)
async def get_version(version_id: str) -> dict[str, Any]:
    """Get a specific version."""
    try:
        version = _version_manager.get_version(version_id)
        if not version:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Version {version_id} not found",
            )

        return {
            "version_id": version.version_id,
            "timestamp": version.timestamp.isoformat(),
            "rule_count": len(version.rules),
            "metadata": version.metadata,
            "rules": [rule.model_dump() for rule in version.rules],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed to get version", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get version: {str(e)}",
        )








