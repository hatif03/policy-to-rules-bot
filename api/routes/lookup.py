"""
API routes for CSV/Excel lookup table import.
"""

from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field

from config import get_logger
from services.document.lookup_importer import LookupTableImporter

router = APIRouter(prefix="/lookup", tags=["lookup"])
logger = get_logger(__name__)


class ImportLookupRequest(BaseModel):
    """Request to import lookup table."""

    input_columns: list[str] = Field(..., description="Column names to use as inputs")
    output_columns: list[str] = Field(..., description="Column names to use as outputs")
    rule_name_prefix: str = Field("LookupRule", description="Prefix for generated rule names")
    has_header: bool = Field(True, description="Whether the file has a header row")


class ImportLookupResponse(BaseModel):
    """Response from lookup table import."""

    rules: list[dict[str, Any]]
    row_count: int
    input_columns: list[str]
    output_columns: list[str]


@router.post(
    "/import/csv",
    response_model=ImportLookupResponse,
    status_code=status.HTTP_200_OK,
    summary="Import CSV lookup table",
    description="Import a CSV file as a lookup table and convert to rules.",
)
async def import_csv_lookup(
    file: UploadFile = File(...),
    input_columns: str = Query(..., description="Comma-separated input column names"),
    output_columns: str = Query(..., description="Comma-separated output column names"),
    rule_name_prefix: str = Query("LookupRule", description="Prefix for generated rule names"),
    has_header: bool = Query(True, description="Whether the file has a header row"),
) -> ImportLookupResponse:
    """Import CSV lookup table."""
    logger.info(
        "CSV lookup import request",
        filename=file.filename,
    )

    try:
        content = await file.read()
        importer = LookupTableImporter()

        # Parse column lists
        input_cols = [col.strip() for col in input_columns.split(",")]
        output_cols = [col.strip() for col in output_columns.split(",")]

        # Import CSV
        lookup_data = importer.import_csv(content, has_header=has_header)

        # Convert to rules
        rules = importer.convert_to_rules(
            lookup_data=lookup_data,
            input_columns=input_cols,
            output_columns=output_cols,
            rule_name_prefix=rule_name_prefix,
        )

        return ImportLookupResponse(
            rules=rules,
            row_count=len(lookup_data),
            input_columns=input_cols,
            output_columns=output_cols,
        )

    except Exception as e:
        logger.exception("CSV lookup import failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"CSV import failed: {str(e)}",
        )


@router.post(
    "/import/excel",
    response_model=ImportLookupResponse,
    status_code=status.HTTP_200_OK,
    summary="Import Excel lookup table",
    description="Import an Excel file as a lookup table and convert to rules.",
)
async def import_excel_lookup(
    file: UploadFile = File(...),
    input_columns: str = Query(..., description="Comma-separated input column names"),
    output_columns: str = Query(..., description="Comma-separated output column names"),
    sheet_name: str | None = Query(None, description="Sheet name (uses first sheet if not specified)"),
    rule_name_prefix: str = Query("LookupRule", description="Prefix for generated rule names"),
    has_header: bool = Query(True, description="Whether the file has a header row"),
) -> ImportLookupResponse:
    """Import Excel lookup table."""
    logger.info(
        "Excel lookup import request",
        filename=file.filename,
        sheet_name=sheet_name,
    )

    try:
        content = await file.read()
        importer = LookupTableImporter()

        # Parse column lists
        input_cols = [col.strip() for col in input_columns.split(",")]
        output_cols = [col.strip() for col in output_columns.split(",")]

        # Import Excel
        lookup_data = importer.import_excel(
            excel_bytes=content,
            sheet_name=sheet_name,
            has_header=has_header,
        )

        # Convert to rules
        rules = importer.convert_to_rules(
            lookup_data=lookup_data,
            input_columns=input_cols,
            output_columns=output_cols,
            rule_name_prefix=rule_name_prefix,
        )

        return ImportLookupResponse(
            rules=rules,
            row_count=len(lookup_data),
            input_columns=input_cols,
            output_columns=output_cols,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.exception("Excel lookup import failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Excel import failed: {str(e)}",
        )

