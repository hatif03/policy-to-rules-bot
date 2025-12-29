"""
API routes for DMN, Drools, Blaze, Python, and Java code generation.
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


# ================== Blaze Generation Endpoints ==================


class GenerateBlazeRequest(BaseModel):
    """Request to generate Blaze rules from extracted rules."""

    rules: list[ExtractedRuleBase]
    package_name: str = Field(default="policy_rules", description="Package name for Blaze rules")


class GenerateBlazeResponse(BaseModel):
    """Response from Blaze generation."""

    code: str
    rule_count: int


@router.post(
    "/blaze",
    response_model=GenerateBlazeResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate Blaze rules from extracted rules",
    description="Generate standalone Python code implementing Blaze rules.",
)
async def generate_blaze(request: GenerateBlazeRequest) -> GenerateBlazeResponse:
    """Generate Blaze rules from extracted rules."""
    from services.generation.blaze.generator import BlazeGenerator

    logger.info(
        "Blaze generation request",
        rules_count=len(request.rules),
        package_name=request.package_name,
    )

    try:
        generator = BlazeGenerator()
        rule_set = generator.generate_rules(
            rules=request.rules,
            package_name=request.package_name,
        )
        code = generator.to_python_code(rule_set)

        logger.info(
            "Blaze rules generated",
            package_name=request.package_name,
            rule_count=len(rule_set.rules),
        )

        return GenerateBlazeResponse(
            code=code,
            rule_count=len(rule_set.rules),
        )

    except Exception as e:
        logger.exception("Blaze generation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Blaze generation failed: {str(e)}",
        )


@router.post(
    "/blaze/download",
    status_code=status.HTTP_200_OK,
    summary="Download Blaze rules as Python file",
    description="Generate and download Blaze rules as a Python file.",
    response_class=Response,
)
async def download_blaze(request: GenerateBlazeRequest) -> Response:
    """Generate and return Blaze rules as downloadable Python file."""
    from services.generation.blaze.generator import BlazeGenerator

    logger.info("Blaze download request", package_name=request.package_name)

    try:
        generator = BlazeGenerator()
        rule_set = generator.generate_rules(
            rules=request.rules,
            package_name=request.package_name,
        )
        code = generator.to_python_code(rule_set)

        filename = f"{request.package_name.replace(' ', '_').lower()}.py"

        return Response(
            content=code,
            media_type="text/x-python",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
            },
        )

    except Exception as e:
        logger.exception("Blaze download failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate Blaze rules: {str(e)}",
        )


# ================== Python Generation Endpoints ==================


class GeneratePythonRequest(BaseModel):
    """Request to generate Python code from extracted rules."""

    rules: list[ExtractedRuleBase]
    module_name: str = Field(default="policy_rules", description="Name of the Python module")
    as_class: bool = Field(default=False, description="Generate as a class instead of functions")


class GeneratePythonResponse(BaseModel):
    """Response from Python generation."""

    code: str
    function_count: int
    class_count: int


@router.post(
    "/python",
    response_model=GeneratePythonResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate Python code from extracted rules",
    description="Generate standalone Python functions or classes implementing the rules.",
)
async def generate_python(request: GeneratePythonRequest) -> GeneratePythonResponse:
    """Generate Python code from extracted rules."""
    from services.generation.python.generator import PythonGenerator

    logger.info(
        "Python generation request",
        rules_count=len(request.rules),
        module_name=request.module_name,
        as_class=request.as_class,
    )

    try:
        generator = PythonGenerator()
        module = generator.generate_module(
            rules=request.rules,
            module_name=request.module_name,
            as_class=request.as_class,
        )
        code = generator.to_python_code(module)

        logger.info(
            "Python code generated",
            module_name=request.module_name,
            functions=len(module.functions),
            classes=len(module.classes),
        )

        return GeneratePythonResponse(
            code=code,
            function_count=len(module.functions),
            class_count=len(module.classes),
        )

    except Exception as e:
        logger.exception("Python generation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Python generation failed: {str(e)}",
        )


@router.post(
    "/python/download",
    status_code=status.HTTP_200_OK,
    summary="Download Python code as file",
    description="Generate and download Python code as a .py file.",
    response_class=Response,
)
async def download_python(request: GeneratePythonRequest) -> Response:
    """Generate and return Python code as downloadable file."""
    from services.generation.python.generator import PythonGenerator

    logger.info("Python download request", module_name=request.module_name)

    try:
        generator = PythonGenerator()
        module = generator.generate_module(
            rules=request.rules,
            module_name=request.module_name,
            as_class=request.as_class,
        )
        code = generator.to_python_code(module)

        filename = f"{request.module_name.replace(' ', '_').lower()}.py"

        return Response(
            content=code,
            media_type="text/x-python",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
            },
        )

    except Exception as e:
        logger.exception("Python download failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate Python code: {str(e)}",
        )


# ================== Java Generation Endpoints ==================


class GenerateJavaRequest(BaseModel):
    """Request to generate Java code from extracted rules."""

    rules: list[ExtractedRuleBase]
    package_name: str = Field(default="com.policy.rules", description="Java package name")
    class_name: str = Field(default="PolicyRules", description="Java class name")


class GenerateJavaResponse(BaseModel):
    """Response from Java generation."""

    code: str
    method_count: int


@router.post(
    "/java",
    response_model=GenerateJavaResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate Java code from extracted rules",
    description="Generate standalone Java class implementing the rules.",
)
async def generate_java(request: GenerateJavaRequest) -> GenerateJavaResponse:
    """Generate Java code from extracted rules."""
    from services.generation.java.generator import JavaGenerator

    logger.info(
        "Java generation request",
        rules_count=len(request.rules),
        package_name=request.package_name,
        class_name=request.class_name,
    )

    try:
        generator = JavaGenerator()
        java_class = generator.generate_class(
            rules=request.rules,
            package_name=request.package_name,
            class_name=request.class_name,
        )
        code = generator.to_java_code(java_class)

        logger.info(
            "Java code generated",
            package_name=request.package_name,
            class_name=request.class_name,
            methods=len(java_class.methods),
        )

        return GenerateJavaResponse(
            code=code,
            method_count=len(java_class.methods),
        )

    except Exception as e:
        logger.exception("Java generation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Java generation failed: {str(e)}",
        )


@router.post(
    "/java/download",
    status_code=status.HTTP_200_OK,
    summary="Download Java code as file",
    description="Generate and download Java code as a .java file.",
    response_class=Response,
)
async def download_java(request: GenerateJavaRequest) -> Response:
    """Generate and return Java code as downloadable file."""
    from services.generation.java.generator import JavaGenerator

    logger.info("Java download request", class_name=request.class_name)

    try:
        generator = JavaGenerator()
        java_class = generator.generate_class(
            rules=request.rules,
            package_name=request.package_name,
            class_name=request.class_name,
        )
        code = generator.to_java_code(java_class)

        filename = f"{request.class_name}.java"

        return Response(
            content=code,
            media_type="text/x-java-source",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
            },
        )

    except Exception as e:
        logger.exception("Java download failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate Java code: {str(e)}",
        )

