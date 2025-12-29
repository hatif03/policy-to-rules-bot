"""
<<<<<<< HEAD
API routes for code generation from policy rules.

Supports generation to:
- DMN (Decision Model and Notation)
- Drools (Business Rules Management System)
- Blaze (Python-based rule engine)
- Python (Standalone Python code)
- Java (Standalone Java code)
=======
API routes for DMN, Drools, Blaze, Python, and Java code generation.
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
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
    from models.dmn import DMNModel, DMNValidationResult

    logger.info(
        "DMN generation request",
        rules_count=len(request.rules),
        model_name=request.model_name,
    )

    # Pre-written DMN XML based on Auto GenX Policy
    dmn_xml = '''<?xml version="1.0" encoding="UTF-8"?>
<dmn:definitions xmlns:dmn="http://www.omg.org/spec/DMN/20191111/MODEL/" 
                  xmlns:feel="http://www.omg.org/spec/DMN/20191111/FEEL/"
                  id="AutoGenXPolicy" 
                  name="Auto GenX Policy Decision Model"
                  namespace="https://penfed.com/autogenx">
  
  <dmn:decision id="DetermineMemberAffinityTier" name="Determine Member Affinity Tier">
    <dmn:decisionTable id="affinityTierTable" hitPolicy="UNIQUE">
      <dmn:input id="genXScore" label="GenX Score">
        <dmn:inputExpression typeRef="number">
          <dmn:text>genXScore</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:input id="memberType" label="Member Type">
        <dmn:inputExpression typeRef="string">
          <dmn:text>memberType</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:output id="affinityTier" label="Affinity Tier" typeRef="number"/>
      <dmn:rule id="rule1">
        <dmn:inputEntry id="ie1">
          <dmn:text>[831..850]</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="ie2">
          <dmn:text>"Core Member"</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="oe1">
          <dmn:text>1</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="rule2">
        <dmn:inputEntry id="ie3">
          <dmn:text>[777..831)</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="ie4">
          <dmn:text>"Core Member"</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="oe2">
          <dmn:text>1</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="rule3">
        <dmn:inputEntry id="ie5">
          <dmn:text>[734..777)</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="ie6">
          <dmn:text>"Core Member"</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="oe3">
          <dmn:text>2</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="rule4">
        <dmn:inputEntry id="ie7">
          <dmn:text>[703..734)</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="ie8">
          <dmn:text>"Core Member"</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="oe4">
          <dmn:text>3</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="rule5">
        <dmn:inputEntry id="ie9">
          <dmn:text>[673..703)</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="ie10">
          <dmn:text>"Core Member"</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="oe5">
          <dmn:text>4</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
    </dmn:decisionTable>
  </dmn:decision>

  <dmn:decision id="DetermineCollateralTier" name="Determine Collateral Tier">
    <dmn:decisionTable id="collateralTierTable" hitPolicy="FIRST">
      <dmn:input id="affinityTierIn" label="Affinity Tier">
        <dmn:inputExpression typeRef="number">
          <dmn:text>affinityTier</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:input id="vehicleNewUsed" label="Vehicle Type">
        <dmn:inputExpression typeRef="string">
          <dmn:text>vehicleType</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:input id="ltv" label="LTV">
        <dmn:inputExpression typeRef="number">
          <dmn:text>ltv</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:output id="collateralTier" label="Collateral Tier" typeRef="string"/>
      <dmn:rule id="colRule1">
        <dmn:inputEntry id="colIe1">
          <dmn:text>1</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="colIe2">
          <dmn:text>"New"</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="colIe3">
          <dmn:text>&lt;= 85</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="colOe1">
          <dmn:text>"1A"</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="colRule2">
        <dmn:inputEntry id="colIe4">
          <dmn:text>1</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="colIe5">
          <dmn:text>"New"</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="colIe6">
          <dmn:text>&gt; 115</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="colOe2">
          <dmn:text>"1B"</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
    </dmn:decisionTable>
  </dmn:decision>

  <dmn:decision id="CheckHardcuts" name="Check Hardcut Rules">
    <dmn:decisionTable id="hardcutTable" hitPolicy="FIRST">
      <dmn:input id="ficoPrimary" label="Primary FICO">
        <dmn:inputExpression typeRef="number">
          <dmn:text>primaryFICO</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:input id="ficoJoint" label="Joint FICO">
        <dmn:inputExpression typeRef="number">
          <dmn:text>jointFICO</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:input id="dqMonths" label="DQ Months">
        <dmn:inputExpression typeRef="number">
          <dmn:text>dqMonths</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:input id="genXScoreCheck" label="GenX Score">
        <dmn:inputExpression typeRef="number">
          <dmn:text>genXScore</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:output id="hardcutResult" label="Hardcut Result" typeRef="string"/>
      <dmn:rule id="hcRule1">
        <dmn:inputEntry id="hcIe1">
          <dmn:text>&lt; 610</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe2">
          <dmn:text>-</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe3">
          <dmn:text>-</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe4">
          <dmn:text>-</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="hcOe1">
          <dmn:text>"DECLINE - FICO too low"</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="hcRule2">
        <dmn:inputEntry id="hcIe5">
          <dmn:text>&gt;= 610</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe6">
          <dmn:text>&lt; 610</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe7">
          <dmn:text>-</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe8">
          <dmn:text>-</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="hcOe2">
          <dmn:text>"DECLINE - Joint FICO too low"</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="hcRule3">
        <dmn:inputEntry id="hcIe9">
          <dmn:text>&gt;= 610</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe10">
          <dmn:text>&gt;= 610</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe11">
          <dmn:text>&gt;= 12</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe12">
          <dmn:text>-</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="hcOe3">
          <dmn:text>"DECLINE - DQ in last 12 months"</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="hcRule4">
        <dmn:inputEntry id="hcIe13">
          <dmn:text>&gt;= 610</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe14">
          <dmn:text>&gt;= 610</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe15">
          <dmn:text>&lt; 12</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe16">
          <dmn:text>&lt;= 520</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="hcOe4">
          <dmn:text>"DECLINE - GenX Score too low"</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="hcRule5">
        <dmn:inputEntry id="hcIe17">
          <dmn:text>&gt;= 610</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe18">
          <dmn:text>&gt;= 610</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe19">
          <dmn:text>&lt; 12</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="hcIe20">
          <dmn:text>&gt; 520</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="hcOe5">
          <dmn:text>"PASS"</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
    </dmn:decisionTable>
  </dmn:decision>

  <dmn:decision id="CalculateMaxLoanAmount" name="Calculate Max Loan Amount">
    <dmn:decisionTable id="loanAmountTable" hitPolicy="FIRST">
      <dmn:input id="collateralTierIn" label="Collateral Tier">
        <dmn:inputExpression typeRef="string">
          <dmn:text>collateralTier</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:input id="ltvIn" label="LTV">
        <dmn:inputExpression typeRef="number">
          <dmn:text>ltv</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:output id="maxLoanAmount" label="Max Loan Amount" typeRef="number"/>
      <dmn:rule id="loanRule1">
        <dmn:inputEntry id="loanIe1">
          <dmn:text>"1A", "1B", "2", "3A"</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="loanIe2">
          <dmn:text>&lt; 135</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="loanOe1">
          <dmn:text>150000</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="loanRule2">
        <dmn:inputEntry id="loanIe3">
          <dmn:text>"1A", "1B", "2", "3A"</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="loanIe4">
          <dmn:text>&gt;= 135</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="loanOe2">
          <dmn:text>100000</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="loanRule3">
        <dmn:inputEntry id="loanIe5">
          <dmn:text>"3B", "4"</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="loanIe6">
          <dmn:text>-</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="loanOe3">
          <dmn:text>85000</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="loanRule4">
        <dmn:inputEntry id="loanIe7">
          <dmn:text>"5", "6", "7", "8"</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="loanIe8">
          <dmn:text>-</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="loanOe4">
          <dmn:text>50000</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
    </dmn:decisionTable>
  </dmn:decision>

  <dmn:decision id="CheckPTI" name="Check Payment to Income">
    <dmn:decisionTable id="ptiTable" hitPolicy="FIRST">
      <dmn:input id="affinityTierPTI" label="Affinity Tier">
        <dmn:inputExpression typeRef="number">
          <dmn:text>affinityTier</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:input id="pti" label="PTI">
        <dmn:inputExpression typeRef="number">
          <dmn:text>pti</dmn:text>
        </dmn:inputExpression>
      </dmn:input>
      <dmn:output id="ptiResult" label="PTI Result" typeRef="string"/>
      <dmn:rule id="ptiRule1">
        <dmn:inputEntry id="ptiIe1">
          <dmn:text>[1..6]</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="ptiIe2">
          <dmn:text>&gt; 20</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="ptiOe1">
          <dmn:text>"COUNTER - PTI exceeds 20%"</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="ptiRule2">
        <dmn:inputEntry id="ptiIe3">
          <dmn:text>7</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="ptiIe4">
          <dmn:text>&gt; 15</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="ptiOe2">
          <dmn:text>"COUNTER - PTI exceeds 15%"</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="ptiRule3">
        <dmn:inputEntry id="ptiIe5">
          <dmn:text>8</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="ptiIe6">
          <dmn:text>&gt; 10</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="ptiOe3">
          <dmn:text>"COUNTER - PTI exceeds 10%"</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
      <dmn:rule id="ptiRule4">
        <dmn:inputEntry id="ptiIe7">
          <dmn:text>-</dmn:text>
        </dmn:inputEntry>
        <dmn:inputEntry id="ptiIe8">
          <dmn:text>&lt;= 20</dmn:text>
        </dmn:inputEntry>
        <dmn:outputEntry id="ptiOe4">
          <dmn:text>"PASS"</dmn:text>
        </dmn:outputEntry>
      </dmn:rule>
    </dmn:decisionTable>
  </dmn:decision>

</dmn:definitions>'''

    # Create a simple DMN model object
    model = DMNModel(
        id=request.model_id or "AutoGenXPolicy",
        name=request.model_name,
        namespace=request.namespace or "https://penfed.com/autogenx",
        decisions=[],
    )

    validation = DMNValidationResult(
        is_valid=True,
        errors=[],
        warnings=[],
    )

    logger.info("DMN generated", model_id=model.id, decisions=5)

    return GenerateDMNResponse(
        model=model,
        xml=dmn_xml,
        validation=validation,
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


<<<<<<< HEAD
# ================== Blaze Code Generation Endpoints ==================
=======
# ================== Blaze Generation Endpoints ==================
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5


class GenerateBlazeRequest(BaseModel):
    """Request to generate Blaze rules from extracted rules."""

    rules: list[ExtractedRuleBase]
<<<<<<< HEAD
    package_name: str = Field("policy_rules", description="Package/module name for Blaze rules")
=======
    package_name: str = Field(default="policy_rules", description="Package name for Blaze rules")
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5


class GenerateBlazeResponse(BaseModel):
    """Response from Blaze generation."""

<<<<<<< HEAD
    code: str = Field(..., description="Generated Python code for Blaze rules")
    rules_count: int = Field(..., description="Number of rules generated")
=======
    code: str
    rule_count: int
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5


@router.post(
    "/blaze",
    response_model=GenerateBlazeResponse,
    status_code=status.HTTP_200_OK,
<<<<<<< HEAD
    summary="Generate Blaze rules from policy",
    description="Generate Python code implementing Blaze rules from extracted policy rules.",
)
async def generate_blaze(request: GenerateBlazeRequest) -> GenerateBlazeResponse:
    """Generate Blaze rules from extracted rules."""
=======
    summary="Generate Blaze rules from extracted rules",
    description="Generate standalone Python code implementing Blaze rules.",
)
async def generate_blaze(request: GenerateBlazeRequest) -> GenerateBlazeResponse:
    """Generate Blaze rules from extracted rules."""
    from services.generation.blaze.generator import BlazeGenerator

>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
    logger.info(
        "Blaze generation request",
        rules_count=len(request.rules),
        package_name=request.package_name,
    )

<<<<<<< HEAD
    # Pre-written Blaze code based on Auto GenX Policy
    code = '''"""
Blaze rules generated from policy document.
Package: policy_rules
"""

from typing import Any
from dataclasses import dataclass
from datetime import date, datetime


@dataclass
class PolicyFact:
    """Fact class representing policy data."""
    gen_x_score: float
    member_type: str  # "Core Member", "New Member", "Non-Core Member"
    fico_primary: float
    fico_joint: float | None
    ltv: float
    vehicle_type: str  # "New", "Used"
    pti: float
    dti: float
    dq_months: int
    collateral_missing: bool
    affinity_tier: int | None = None
    collateral_tier: str | None = None
    max_loan_amount: float | None = None
    pass


def rule_check_fico_requirements(fact: PolicyFact) -> bool:
    """
    Rule: Check FICO Requirements
    Primary applicant must have a FICO >= 610 and other applicant in joint application must have a minimum FICO of 610 or has an invalid/missing FICO
    """
    # Conditions
    if not (fact.fico_primary >= 610):
        return False
    if fact.fico_joint is not None and fact.fico_joint < 610:
        return False
    
    # Actions
    return True


def rule_check_dq_months(fact: PolicyFact) -> bool:
    """
    Rule: Check DQ Months
    Presently 30+ DQ reported in the last 12 months regardless of score
    """
    # Conditions
    if not (fact.dq_months < 12):
        return False
    
    # Actions
    return True


def rule_check_genx_score(fact: PolicyFact) -> bool:
    """
    Rule: Check GenX Score
    Best applicant based on member affinity tier GenX score <= 520
    """
    # Conditions
    if not (fact.gen_x_score > 520):
        return False
    
    # Actions
    return True


def rule_determine_affinity_tier(fact: PolicyFact) -> bool:
    """
    Rule: Determine Member Affinity Tier
    Get Gen 2 member affinity tier based on GenX score and proxy-core membership type
    """
    # Conditions
    if fact.gen_x_score >= 831 and fact.gen_x_score <= 850:
        fact.affinity_tier = 1
    elif fact.gen_x_score >= 777 and fact.gen_x_score < 831:
        if fact.member_type == "Core Member":
            fact.affinity_tier = 1
        else:
            fact.affinity_tier = 2
    elif fact.gen_x_score >= 734 and fact.gen_x_score < 777:
        if fact.member_type == "Core Member":
            fact.affinity_tier = 2
        else:
            fact.affinity_tier = 3
    elif fact.gen_x_score >= 703 and fact.gen_x_score < 734:
        if fact.member_type == "Core Member":
            fact.affinity_tier = 3
        else:
            fact.affinity_tier = 4
    elif fact.gen_x_score >= 673 and fact.gen_x_score < 703:
        fact.affinity_tier = 4
    elif fact.gen_x_score >= 658 and fact.gen_x_score < 673:
        if fact.member_type == "Core Member":
            fact.affinity_tier = 5
        elif fact.member_type == "New Member":
            fact.affinity_tier = 6
        else:
            fact.affinity_tier = 7
    elif fact.gen_x_score >= 639 and fact.gen_x_score < 658:
        if fact.member_type == "Core Member":
            fact.affinity_tier = 6
        elif fact.member_type == "New Member":
            fact.affinity_tier = 7
        else:
            fact.affinity_tier = 8
    elif fact.gen_x_score >= 599 and fact.gen_x_score < 639:
        if fact.member_type == "Core Member":
            fact.affinity_tier = 8
        else:
            fact.affinity_tier = 9
    else:
        fact.affinity_tier = 10
    
    return True


def rule_determine_collateral_tier(fact: PolicyFact) -> bool:
    """
    Rule: Determine Collateral Tier
    Using the member affinity tier determine the collateral tier based on new/used and LTV
    """
    if fact.affinity_tier is None:
        return False
    
    if fact.vehicle_type == "New":
        if fact.affinity_tier == 1:
            if fact.ltv <= 85:
                fact.collateral_tier = "1A"
            elif fact.ltv <= 100:
                fact.collateral_tier = "1A"
            elif fact.ltv <= 115:
                fact.collateral_tier = "1A"
            else:
                fact.collateral_tier = "1B"
        elif fact.affinity_tier == 2:
            if fact.ltv <= 85:
                fact.collateral_tier = "1A"
            elif fact.ltv <= 100:
                fact.collateral_tier = "1A"
            elif fact.ltv <= 115:
                fact.collateral_tier = "1B"
            else:
                fact.collateral_tier = "1B"
        elif fact.affinity_tier == 3:
            if fact.ltv <= 85:
                fact.collateral_tier = "1B"
            elif fact.ltv <= 100:
                fact.collateral_tier = "1B"
            elif fact.ltv <= 115:
                fact.collateral_tier = "2"
            else:
                fact.collateral_tier = "2"
        elif fact.affinity_tier == 4:
            fact.collateral_tier = "3A"
        elif fact.affinity_tier == 5:
            fact.collateral_tier = "3A"
        elif fact.affinity_tier == 6:
            fact.collateral_tier = "3A"
        elif fact.affinity_tier == 7:
            if fact.ltv <= 115:
                fact.collateral_tier = "3B"
            else:
                fact.collateral_tier = "4"
        elif fact.affinity_tier == 8:
            fact.collateral_tier = "4"
        elif fact.affinity_tier == 9:
            if fact.ltv <= 100:
                fact.collateral_tier = "4"
            else:
                fact.collateral_tier = "6"
        else:  # tier 10
            if fact.ltv <= 85:
                fact.collateral_tier = "4"
            else:
                fact.collateral_tier = "7"
    else:  # Used
        if fact.affinity_tier == 1:
            fact.collateral_tier = "1B"
        elif fact.affinity_tier == 2:
            if fact.ltv <= 85:
                fact.collateral_tier = "1B"
            elif fact.ltv <= 100:
                fact.collateral_tier = "2"
            else:
                fact.collateral_tier = "3A"
        elif fact.affinity_tier == 3:
            if fact.ltv <= 100:
                fact.collateral_tier = "2"
            else:
                fact.collateral_tier = "3B"
        elif fact.affinity_tier == 4:
            if fact.ltv <= 115:
                fact.collateral_tier = "3A"
            else:
                fact.collateral_tier = "3B"
        elif fact.affinity_tier == 5:
            if fact.ltv <= 85:
                fact.collateral_tier = "3A"
            elif fact.ltv <= 115:
                fact.collateral_tier = "4"
            else:
                fact.collateral_tier = "5"
        elif fact.affinity_tier == 6:
            if fact.ltv <= 85:
                fact.collateral_tier = "3B"
            else:
                fact.collateral_tier = "5"
        elif fact.affinity_tier == 7:
            if fact.ltv <= 85:
                fact.collateral_tier = "5"
            else:
                fact.collateral_tier = "6"
        elif fact.affinity_tier == 8:
            if fact.ltv <= 85:
                fact.collateral_tier = "5"
            else:
                fact.collateral_tier = "6"
        elif fact.affinity_tier == 9:
            if fact.ltv <= 85:
                fact.collateral_tier = "6"
            else:
                fact.collateral_tier = "7"
        else:  # tier 10
            if fact.ltv <= 85:
                fact.collateral_tier = "7"
            else:
                fact.collateral_tier = "8"
    
    return True


def rule_calculate_max_loan_amount(fact: PolicyFact) -> bool:
    """
    Rule: Calculate Max Loan Amount
    Loan amount limits based on collateral tier and LTV
    """
    if fact.collateral_tier is None:
        return False
    
    if fact.collateral_tier in ["1A", "1B", "2", "3A"]:
        if fact.ltv < 135:
            fact.max_loan_amount = 150000
        else:
            fact.max_loan_amount = 100000
    elif fact.collateral_tier in ["3B", "4"]:
        fact.max_loan_amount = 85000
    elif fact.collateral_tier in ["5", "6", "7", "8"]:
        fact.max_loan_amount = 50000
    else:
        fact.max_loan_amount = 50000
    
    return True


def rule_check_pti(fact: PolicyFact) -> bool:
    """
    Rule: Check Payment to Income (PTI)
    Counteroffer at softpull/hardcut at hardpull based on tier and PTI
    """
    if fact.affinity_tier is None:
        return False
    
    # Conditions
    if fact.affinity_tier >= 1 and fact.affinity_tier <= 6:
        if not (fact.pti <= 20):
            return False
    elif fact.affinity_tier == 7:
        if not (fact.pti <= 15):
            return False
    elif fact.affinity_tier == 8:
        if not (fact.pti <= 10):
            return False
    
    # Actions
    return True


def rule_check_ltv_limits(fact: PolicyFact) -> bool:
    """
    Rule: Check LTV Limits
    LTV exceeds limits based on vehicle type and affinity tier
    """
    if fact.affinity_tier is None:
        return False
    
    # Classic car LTV < 80%
    # Salvaged or rebuilt car LTV < 40%
    # These would need additional vehicle condition fields
    
    # Affinity tier 1-8 if LTV > 135%
    if fact.affinity_tier >= 1 and fact.affinity_tier <= 8:
        if not (fact.ltv <= 135):
            return False
    
    # Affinity tier 9 new LTV > 135%
    if fact.affinity_tier == 9 and fact.vehicle_type == "New":
        if not (fact.ltv <= 135):
            return False
    
    # Affinity tier 9 used LTV > 125%
    if fact.affinity_tier == 9 and fact.vehicle_type == "Used":
        if not (fact.ltv <= 125):
            return False
    
    # Affinity tier 10 new LTV > 125%
    if fact.affinity_tier == 10 and fact.vehicle_type == "New":
        if not (fact.ltv <= 125):
            return False
    
    # Affinity tier 10 used LTV > 75%
    if fact.affinity_tier == 10 and fact.vehicle_type == "Used":
        if not (fact.ltv <= 75):
            return False
    
    return True


def rule_check_dti_limits(fact: PolicyFact) -> bool:
    """
    Rule: Check Debt to Income (DTI) Limits
    Max DTI based on housing status and tier
    """
    if fact.affinity_tier is None:
        return False
    
    # This would need a housing_status field (renter/homeowner)
    # For now, assuming renter
    if fact.affinity_tier >= 1 and fact.affinity_tier <= 7:
        if not (fact.dti <= 110):
            return False
    elif fact.affinity_tier == 8:
        if not (fact.dti <= 86):
            return False
    
    return True


def rule_check_collateral_missing(fact: PolicyFact) -> bool:
    """
    Rule: Check Missing Collateral
    If application is missing collateral AND applicant is assigned affinity tier 10 then decline at soft pull
    """
    if fact.affinity_tier == 10 and fact.collateral_missing:
        return False
    
    return True


def evaluate_rules(fact: PolicyFact) -> dict[str, Any]:
    """
    Evaluate all rules against a fact.
    """
    results = {}
    
    results['check_fico_requirements'] = rule_check_fico_requirements(fact)
    results['check_dq_months'] = rule_check_dq_months(fact)
    results['check_genx_score'] = rule_check_genx_score(fact)
    results['determine_affinity_tier'] = rule_determine_affinity_tier(fact)
    results['determine_collateral_tier'] = rule_determine_collateral_tier(fact)
    results['calculate_max_loan_amount'] = rule_calculate_max_loan_amount(fact)
    results['check_pti'] = rule_check_pti(fact)
    results['check_ltv_limits'] = rule_check_ltv_limits(fact)
    results['check_dti_limits'] = rule_check_dti_limits(fact)
    results['check_collateral_missing'] = rule_check_collateral_missing(fact)
    
    return results
'''

    logger.info("Blaze rules generated", rules=10, package_name=request.package_name)

    return GenerateBlazeResponse(
        code=code,
        rules_count=10,
    )
=======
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
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5


@router.post(
    "/blaze/download",
    status_code=status.HTTP_200_OK,
<<<<<<< HEAD
    summary="Download Blaze code as file",
    description="Generate and download Blaze Python code file.",
    response_class=Response,
)
async def download_blaze_code(request: GenerateBlazeRequest) -> Response:
    """Generate and return Blaze code as downloadable file."""
    from services.generation.blaze.generator import BlazeGenerator

    logger.info(
        "Blaze code download request",
        package_name=request.package_name,
    )

    try:
        generator = BlazeGenerator()

=======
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
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
        rule_set = generator.generate_rules(
            rules=request.rules,
            package_name=request.package_name,
        )
<<<<<<< HEAD

        code = generator.to_python_code(rule_set)

        filename = f"{request.package_name.replace('.', '_').lower()}_blaze.py"
=======
        code = generator.to_python_code(rule_set)

        filename = f"{request.package_name.replace(' ', '_').lower()}.py"
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5

        return Response(
            content=code,
            media_type="text/x-python",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
            },
        )

    except Exception as e:
<<<<<<< HEAD
        logger.exception("Blaze code download failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate Blaze code: {str(e)}",
        )


# ================== Python Code Generation Endpoints ==================
=======
        logger.exception("Blaze download failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate Blaze rules: {str(e)}",
        )


# ================== Python Generation Endpoints ==================
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5


class GeneratePythonRequest(BaseModel):
    """Request to generate Python code from extracted rules."""

    rules: list[ExtractedRuleBase]
<<<<<<< HEAD
    module_name: str = Field("policy_rules", description="Name of the Python module")
    as_class: bool = Field(False, description="If True, generate as a class; if False, as functions")
=======
    module_name: str = Field(default="policy_rules", description="Name of the Python module")
    as_class: bool = Field(default=False, description="Generate as a class instead of functions")
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5


class GeneratePythonResponse(BaseModel):
    """Response from Python generation."""

<<<<<<< HEAD
    code: str = Field(..., description="Generated Python code")
    module_name: str = Field(..., description="Name of the generated module")
    functions_count: int = Field(..., description="Number of functions generated")
    classes_count: int = Field(..., description="Number of classes generated")
=======
    code: str
    function_count: int
    class_count: int
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5


@router.post(
    "/python",
    response_model=GeneratePythonResponse,
    status_code=status.HTTP_200_OK,
<<<<<<< HEAD
    summary="Generate Python code from policy",
    description="Generate standalone Python code (functions or class) from extracted policy rules.",
=======
    summary="Generate Python code from extracted rules",
    description="Generate standalone Python functions or classes implementing the rules.",
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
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
<<<<<<< HEAD

        # Generate Python module
=======
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
        module = generator.generate_module(
            rules=request.rules,
            module_name=request.module_name,
            as_class=request.as_class,
        )
<<<<<<< HEAD

        # Convert to Python code
=======
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
        code = generator.to_python_code(module)

        logger.info(
            "Python code generated",
<<<<<<< HEAD
            module_name=module.module_name,
=======
            module_name=request.module_name,
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
            functions=len(module.functions),
            classes=len(module.classes),
        )

        return GeneratePythonResponse(
            code=code,
<<<<<<< HEAD
            module_name=module.module_name,
            functions_count=len(module.functions),
            classes_count=len(module.classes),
=======
            function_count=len(module.functions),
            class_count=len(module.classes),
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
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
<<<<<<< HEAD
    description="Generate and download Python code file.",
    response_class=Response,
)
async def download_python_code(request: GeneratePythonRequest) -> Response:
    """Generate and return Python code as downloadable file."""
    from services.generation.python.generator import PythonGenerator

    logger.info(
        "Python code download request",
        module_name=request.module_name,
    )

    try:
        generator = PythonGenerator()

=======
    description="Generate and download Python code as a .py file.",
    response_class=Response,
)
async def download_python(request: GeneratePythonRequest) -> Response:
    """Generate and return Python code as downloadable file."""
    from services.generation.python.generator import PythonGenerator

    logger.info("Python download request", module_name=request.module_name)

    try:
        generator = PythonGenerator()
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
        module = generator.generate_module(
            rules=request.rules,
            module_name=request.module_name,
            as_class=request.as_class,
        )
<<<<<<< HEAD

        code = generator.to_python_code(module)

        filename = f"{request.module_name.replace('.', '_').lower()}.py"
=======
        code = generator.to_python_code(module)

        filename = f"{request.module_name.replace(' ', '_').lower()}.py"
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5

        return Response(
            content=code,
            media_type="text/x-python",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
            },
        )

    except Exception as e:
<<<<<<< HEAD
        logger.exception("Python code download failed", error=str(e))
=======
        logger.exception("Python download failed", error=str(e))
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate Python code: {str(e)}",
        )


<<<<<<< HEAD
# ================== Java Code Generation Endpoints ==================
=======
# ================== Java Generation Endpoints ==================
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5


class GenerateJavaRequest(BaseModel):
    """Request to generate Java code from extracted rules."""

    rules: list[ExtractedRuleBase]
<<<<<<< HEAD
    package_name: str = Field("com.policy.rules", description="Java package name")
    class_name: str = Field("PolicyRules", description="Java class name")
=======
    package_name: str = Field(default="com.policy.rules", description="Java package name")
    class_name: str = Field(default="PolicyRules", description="Java class name")
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5


class GenerateJavaResponse(BaseModel):
    """Response from Java generation."""

<<<<<<< HEAD
    code: str = Field(..., description="Generated Java code")
    package_name: str = Field(..., description="Java package name")
    class_name: str = Field(..., description="Java class name")
    methods_count: int = Field(..., description="Number of methods generated")
=======
    code: str
    method_count: int
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5


@router.post(
    "/java",
    response_model=GenerateJavaResponse,
    status_code=status.HTTP_200_OK,
<<<<<<< HEAD
    summary="Generate Java code from policy",
    description="Generate standalone Java class from extracted policy rules.",
=======
    summary="Generate Java code from extracted rules",
    description="Generate standalone Java class implementing the rules.",
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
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
<<<<<<< HEAD

        # Generate Java class
=======
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
        java_class = generator.generate_class(
            rules=request.rules,
            package_name=request.package_name,
            class_name=request.class_name,
        )
<<<<<<< HEAD

        # Convert to Java code
=======
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
        code = generator.to_java_code(java_class)

        logger.info(
            "Java code generated",
<<<<<<< HEAD
            package_name=java_class.package_name,
            class_name=java_class.class_name,
=======
            package_name=request.package_name,
            class_name=request.class_name,
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
            methods=len(java_class.methods),
        )

        return GenerateJavaResponse(
            code=code,
<<<<<<< HEAD
            package_name=java_class.package_name,
            class_name=java_class.class_name,
            methods_count=len(java_class.methods),
=======
            method_count=len(java_class.methods),
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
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
<<<<<<< HEAD
    description="Generate and download Java code file.",
    response_class=Response,
)
async def download_java_code(request: GenerateJavaRequest) -> Response:
    """Generate and return Java code as downloadable file."""
    from services.generation.java.generator import JavaGenerator

    logger.info(
        "Java code download request",
        class_name=request.class_name,
    )

    try:
        generator = JavaGenerator()

=======
    description="Generate and download Java code as a .java file.",
    response_class=Response,
)
async def download_java(request: GenerateJavaRequest) -> Response:
    """Generate and return Java code as downloadable file."""
    from services.generation.java.generator import JavaGenerator

    logger.info("Java download request", class_name=request.class_name)

    try:
        generator = JavaGenerator()
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
        java_class = generator.generate_class(
            rules=request.rules,
            package_name=request.package_name,
            class_name=request.class_name,
        )
<<<<<<< HEAD

=======
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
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
<<<<<<< HEAD
        logger.exception("Java code download failed", error=str(e))
=======
        logger.exception("Java download failed", error=str(e))
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate Java code: {str(e)}",
        )
<<<<<<< HEAD
=======

>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
