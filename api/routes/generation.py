"""
API routes for DMN and Drools code generation.
"""

from pydantic import BaseModel, Field

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import Response

from config import get_logger
from models.dmn import (
    DMNModel,
    DMNValidationResult,
)
from models.drools import (
    DRLFile,
    DroolsValidationResult,
    KJARConfig,
)
from models.rule import ExtractedRuleBase

logger = get_logger(__name__)
router = APIRouter(prefix="/generate", tags=["generation"])


class GenerateDMNRequest(BaseModel):
    """Request to generate DMN from rules."""

    rules: list[ExtractedRuleBase]
    model_name: str = Field(..., min_length=1, description="Name for the DMN model")
    model_id: str | None = None
    namespace: str | None = None


class GenerateDMNResponse(BaseModel):
    """Response from DMN generation."""

    model: DMNModel
    xml: str
    validation: DMNValidationResult


class ValidateDMNRequest(BaseModel):
    """Request to validate DMN XML."""

    xml: str = Field(..., min_length=10, description="DMN XML content")


class ValidateDMNModelRequest(BaseModel):
    """Request to validate a DMN model."""

    model: DMNModel


@router.post(
    "/dmn",
    response_model=GenerateDMNResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate DMN from rules",
    description="Generate DMN model and XML from extracted rules.",
)
async def generate_dmn(request: GenerateDMNRequest) -> GenerateDMNResponse:
    """Generate DMN from extracted rules."""
    from services.generation.dmn.generator import DMNGenerator
    from services.generation.dmn.validator import DMNValidator

    logger.info(
        "DMN generation request",
        rules_count=len(request.rules),
        model_name=request.model_name,
    )

    try:
        generator = DMNGenerator()
        validator = DMNValidator()

        # Generate model
        model = generator.generate_model(
            rules=request.rules,
            model_name=request.model_name,
            model_id=request.model_id,
            namespace=request.namespace,
        )

        # Generate XML
        xml = generator.to_xml(model)

        # Validate
        validation = validator.validate(model)

        logger.info(
            "DMN generated",
            model_id=model.id,
            decisions=len(model.decisions),
            is_valid=validation.is_valid,
        )

        return GenerateDMNResponse(
            model=model,
            xml=xml,
            validation=validation,
        )

    except Exception as e:
        logger.exception("DMN generation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"DMN generation failed: {str(e)}",
        )


@router.post(
    "/dmn/validate",
    response_model=DMNValidationResult,
    status_code=status.HTTP_200_OK,
    summary="Validate DMN XML",
    description="Validate DMN XML content for correctness.",
)
async def validate_dmn_xml(request: ValidateDMNRequest) -> DMNValidationResult:
    """Validate DMN XML content."""
    from services.generation.dmn.validator import DMNValidator

    logger.info(
        "DMN XML validation request",
        xml_length=len(request.xml),
    )

    try:
        validator = DMNValidator()
        result = validator.validate_xml(request.xml)

        logger.info(
            "DMN XML validated",
            is_valid=result.is_valid,
            errors=len(result.errors),
            warnings=len(result.warnings),
        )

        return result

    except Exception as e:
        logger.exception("DMN validation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Validation failed: {str(e)}",
        )


@router.post(
    "/dmn/validate-model",
    response_model=DMNValidationResult,
    status_code=status.HTTP_200_OK,
    summary="Validate DMN model",
    description="Validate a DMN model object.",
)
async def validate_dmn_model(request: ValidateDMNModelRequest) -> DMNValidationResult:
    """Validate a DMN model object."""
    from services.generation.dmn.validator import DMNValidator

    logger.info(
        "DMN model validation request",
        model_id=request.model.id,
    )

    try:
        validator = DMNValidator()
        result = validator.validate(request.model)

        return result

    except Exception as e:
        logger.exception("DMN model validation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Validation failed: {str(e)}",
        )


@router.post(
    "/dmn/import",
    response_model=GenerateDMNResponse,
    status_code=status.HTTP_200_OK,
    summary="Import DMN from XML",
    description="Import and parse existing DMN XML file for round-trip editing.",
)
async def import_dmn_xml(request: ValidateDMNRequest) -> GenerateDMNResponse:
    """Import DMN XML and convert to model."""
    from services.generation.dmn.importer import DMNImporter
    from services.generation.dmn.generator import DMNGenerator
    from services.generation.dmn.validator import DMNValidator

    logger.info(
        "DMN import request",
        xml_length=len(request.xml),
    )

    try:
        importer = DMNImporter()
        generator = DMNGenerator()
        validator = DMNValidator()

        # Parse XML into model
        model = importer.parse_xml(request.xml)

        # Generate XML from model (round-trip)
        xml = generator.to_xml(model)

        # Validate
        validation = validator.validate(model)

        logger.info(
            "DMN imported",
            model_id=model.id,
            decisions=len(model.decisions),
            is_valid=validation.is_valid,
        )

        return GenerateDMNResponse(
            model=model,
            xml=xml,
            validation=validation,
        )

    except Exception as e:
        logger.exception("DMN import failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"DMN import failed: {str(e)}",
        )


@router.post(
    "/dmn/xml",
    status_code=status.HTTP_200_OK,
    summary="Download DMN as XML file",
    description="Generate and download DMN XML file.",
    response_class=Response,
)
async def download_dmn_xml(request: GenerateDMNRequest) -> Response:
    """Generate and return DMN XML as downloadable file."""
    from services.generation.dmn.generator import DMNGenerator

    logger.info(
        "DMN XML download request",
        model_name=request.model_name,
    )

    try:
        generator = DMNGenerator()

        model = generator.generate_model(
            rules=request.rules,
            model_name=request.model_name,
            model_id=request.model_id,
            namespace=request.namespace,
        )

        xml = generator.to_xml(model)

        filename = f"{request.model_name.replace(' ', '_').lower()}.dmn"

        return Response(
            content=xml,
            media_type="application/xml",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
            },
        )

    except Exception as e:
        logger.exception("DMN XML download failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate DMN: {str(e)}",
        )


# ================== Drools Generation Endpoints ==================


class GenerateDroolsRequest(BaseModel):
    """Request to generate Drools DRL from rules."""

    rules: list[ExtractedRuleBase]
    package_name: str = Field(..., min_length=1, description="Package name for DRL")
    fact_type: str = Field("Fact", description="Name of the fact type")


class GenerateDroolsResponse(BaseModel):
    """Response from Drools generation."""

    drl: DRLFile
    drl_content: str
    validation: DroolsValidationResult


class GenerateKJARRequest(BaseModel):
    """Request to generate a KJAR package."""

    rules: list[ExtractedRuleBase]
    group_id: str = Field(..., description="Maven group ID")
    artifact_id: str = Field(..., description="Maven artifact ID")
    version: str = Field("1.0.0", description="Version")
    package_name: str | None = Field(None, description="Optional package name")


class GenerateKJARResponse(BaseModel):
    """Response from KJAR generation."""

    kjar: KJARConfig
    drl_content: str
    kmodule_xml: str
    pom_xml: str
    validation: DroolsValidationResult


class ValidateDroolsRequest(BaseModel):
    """Request to validate DRL content."""

    drl_content: str = Field(..., min_length=10, description="DRL content to validate")


class ImportDroolsRequest(BaseModel):
    """Request to import DRL content."""

    drl_content: str = Field(..., min_length=10, description="DRL content to import")


@router.post(
    "/drools",
    response_model=GenerateDroolsResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate Drools DRL from rules",
    description="Generate Drools DRL file from extracted rules.",
)
async def generate_drools(request: GenerateDroolsRequest) -> GenerateDroolsResponse:
    """Generate Drools DRL from extracted rules."""
    from services.generation.drools.generator import DroolsGenerator
    from services.generation.drools.validator import DroolsValidator

    logger.info(
        "Drools generation request",
        rules_count=len(request.rules),
        package_name=request.package_name,
    )

    try:
        generator = DroolsGenerator()
        validator = DroolsValidator()

        # Generate DRL
        drl = generator.generate_drl(
            rules=request.rules,
            package_name=request.package_name,
            fact_type=request.fact_type,
        )

        # Convert to string
        drl_content = generator.to_drl_string(drl)

        # Validate
        validation = validator.validate(drl)

        logger.info(
            "Drools generated",
            rules=len(drl.rules),
            is_valid=validation.is_valid,
        )

        return GenerateDroolsResponse(
            drl=drl,
            drl_content=drl_content,
            validation=validation,
        )

    except Exception as e:
        logger.exception("Drools generation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Drools generation failed: {str(e)}",
        )


@router.post(
    "/drools/kjar",
    response_model=GenerateKJARResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate KJAR package",
    description="Generate a complete KJAR package with DRL, kmodule.xml, and pom.xml.",
)
async def generate_kjar(request: GenerateKJARRequest) -> GenerateKJARResponse:
    """Generate a complete KJAR package."""
    from services.generation.drools.generator import DroolsGenerator
    from services.generation.drools.validator import DroolsValidator

    logger.info(
        "KJAR generation request",
        group_id=request.group_id,
        artifact_id=request.artifact_id,
    )

    try:
        generator = DroolsGenerator()
        validator = DroolsValidator()

        # Generate KJAR
        kjar = generator.generate_kjar(
            rules=request.rules,
            group_id=request.group_id,
            artifact_id=request.artifact_id,
            version=request.version,
            package_name=request.package_name,
        )

        # Generate files
        drl_content = generator.to_drl_string(kjar.drl_files[0]) if kjar.drl_files else ""
        kmodule_xml = generator.generate_kmodule_xml(kjar)
        pom_xml = generator.generate_pom_xml(kjar)

        # Validate
        validation = validator.validate(kjar.drl_files[0]) if kjar.drl_files else DroolsValidationResult(is_valid=True)

        logger.info(
            "KJAR generated",
            artifact_id=request.artifact_id,
            is_valid=validation.is_valid,
        )

        return GenerateKJARResponse(
            kjar=kjar,
            drl_content=drl_content,
            kmodule_xml=kmodule_xml,
            pom_xml=pom_xml,
            validation=validation,
        )

    except Exception as e:
        logger.exception("KJAR generation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"KJAR generation failed: {str(e)}",
        )


@router.post(
    "/drools/import",
    response_model=GenerateDroolsResponse,
    status_code=status.HTTP_200_OK,
    summary="Import Drools DRL",
    description="Import and parse existing DRL file for round-trip editing.",
)
async def import_drools(request: ImportDroolsRequest) -> GenerateDroolsResponse:
    """Import DRL content and convert to DRLFile."""
    from services.generation.drools.importer import DroolsImporter
    from services.generation.drools.generator import DroolsGenerator
    from services.generation.drools.validator import DroolsValidator

    logger.info(
        "Drools import request",
        drl_length=len(request.drl_content),
    )

    try:
        importer = DroolsImporter()
        generator = DroolsGenerator()
        validator = DroolsValidator()

        # Parse DRL into DRLFile
        drl = importer.parse_drl(request.drl_content)

        # Generate DRL string from model (round-trip)
        drl_content = generator.to_drl_string(drl)

        # Validate
        validation = validator.validate(drl)

        logger.info(
            "Drools imported",
            package=drl.package_name,
            rules=len(drl.rules),
            is_valid=validation.is_valid,
        )

        return GenerateDroolsResponse(
            drl=drl,
            drl_content=drl_content,
            validation=validation,
        )

    except Exception as e:
        logger.exception("Drools import failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Drools import failed: {str(e)}",
        )


@router.post(
    "/drools/validate",
    response_model=DroolsValidationResult,
    status_code=status.HTTP_200_OK,
    summary="Validate Drools DRL",
    description="Validate Drools DRL content.",
)
async def validate_drools(request: ValidateDroolsRequest) -> DroolsValidationResult:
    """Validate Drools DRL content."""
    from services.generation.drools.validator import DroolsValidator

    logger.info(
        "Drools validation request",
        content_length=len(request.drl_content),
    )

    try:
        validator = DroolsValidator()
        result = validator.validate_drl_string(request.drl_content)

        logger.info(
            "Drools validated",
            is_valid=result.is_valid,
            errors=len(result.errors),
        )

        return result

    except Exception as e:
        logger.exception("Drools validation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Validation failed: {str(e)}",
        )


@router.post(
    "/drools/drl",
    status_code=status.HTTP_200_OK,
    summary="Download DRL file",
    description="Generate and download DRL file.",
    response_class=Response,
)
async def download_drl(request: GenerateDroolsRequest) -> Response:
    """Generate and return DRL as downloadable file."""
    from services.generation.drools.generator import DroolsGenerator

    logger.info(
        "DRL download request",
        package_name=request.package_name,
    )

    try:
        generator = DroolsGenerator()

        drl = generator.generate_drl(
            rules=request.rules,
            package_name=request.package_name,
            fact_type=request.fact_type,
        )

        drl_content = generator.to_drl_string(drl)

        # Generate filename from package
        filename = f"{request.package_name.replace('.', '_')}.drl"

        return Response(
            content=drl_content,
            media_type="text/plain",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
            },
        )

    except Exception as e:
        logger.exception("DRL download failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate DRL: {str(e)}",
        )

