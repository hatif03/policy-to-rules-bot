"""
API routes for simulation and testing.
"""

from pydantic import BaseModel, Field

from fastapi import APIRouter, HTTPException, status

from config import get_logger
from models.dmn import DMNModel
from models.drools import DRLFile
from models.simulation import (
    SimulationResult,
    TestCase,
    TestSuiteResult,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/simulate", tags=["simulation"])


class DMNSimulationRequest(BaseModel):
    """Request to run DMN simulation."""

    model: DMNModel
    inputs: dict = Field(..., description="Input values for simulation")


class DroolsSimulationRequest(BaseModel):
    """Request to run Drools simulation."""

    drl: DRLFile
    fact_values: dict = Field(..., description="Fact field values")


class DMNTestRequest(BaseModel):
    """Request to run DMN tests."""

    model: DMNModel
    test_cases: list[TestCase]


class DroolsTestRequest(BaseModel):
    """Request to run Drools tests."""

    drl: DRLFile
    test_cases: list[TestCase]


@router.post(
    "/dmn",
    response_model=SimulationResult,
    status_code=status.HTTP_200_OK,
    summary="Simulate DMN execution",
    description="Run a simulation of DMN model with given inputs.",
)
async def simulate_dmn(request: DMNSimulationRequest) -> SimulationResult:
    """Run DMN simulation."""
    from services.simulation.runner import SimulationRunner

    logger.info(
        "DMN simulation request",
        inputs=list(request.inputs.keys()),
        decisions=len(request.model.decisions),
    )

    try:
        runner = SimulationRunner()
        result = runner.run_dmn_simulation(request.model, request.inputs)

        logger.info(
            "DMN simulation completed",
            rules_fired=len(result.rules_fired),
            execution_time=result.execution_time_ms,
        )

        return result

    except Exception as e:
        logger.exception("DMN simulation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Simulation failed: {str(e)}",
        )


@router.post(
    "/drools",
    response_model=SimulationResult,
    status_code=status.HTTP_200_OK,
    summary="Simulate Drools execution",
    description="Run a simulation of Drools rules with given fact values.",
)
async def simulate_drools(request: DroolsSimulationRequest) -> SimulationResult:
    """Run Drools simulation."""
    from services.simulation.runner import SimulationRunner

    logger.info(
        "Drools simulation request",
        fact_values=list(request.fact_values.keys()),
        rules=len(request.drl.rules),
    )

    try:
        runner = SimulationRunner()
        result = runner.run_drools_simulation(request.drl, request.fact_values)

        logger.info(
            "Drools simulation completed",
            rules_fired=len(result.rules_fired),
            execution_time=result.execution_time_ms,
        )

        return result

    except Exception as e:
        logger.exception("Drools simulation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Simulation failed: {str(e)}",
        )


@router.post(
    "/dmn/test",
    response_model=TestSuiteResult,
    status_code=status.HTTP_200_OK,
    summary="Run DMN test suite",
    description="Execute test cases against a DMN model.",
)
async def test_dmn(request: DMNTestRequest) -> TestSuiteResult:
    """Run DMN test suite."""
    from services.simulation.test_executor import TestExecutor

    logger.info(
        "DMN test request",
        test_count=len(request.test_cases),
        decisions=len(request.model.decisions),
    )

    try:
        executor = TestExecutor()
        result = await executor.execute_dmn_tests(
            request.model,
            request.test_cases,
        )

        logger.info(
            "DMN tests completed",
            passed=result.passed,
            failed=result.failed,
            errors=result.errors,
        )

        return result

    except Exception as e:
        logger.exception("DMN test execution failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Test execution failed: {str(e)}",
        )


@router.post(
    "/drools/test",
    response_model=TestSuiteResult,
    status_code=status.HTTP_200_OK,
    summary="Run Drools test suite",
    description="Execute test cases against Drools rules.",
)
async def test_drools(request: DroolsTestRequest) -> TestSuiteResult:
    """Run Drools test suite."""
    from services.simulation.test_executor import TestExecutor

    logger.info(
        "Drools test request",
        test_count=len(request.test_cases),
        rules=len(request.drl.rules),
    )

    try:
        executor = TestExecutor()
        result = await executor.execute_drools_tests(
            request.drl,
            request.test_cases,
        )

        logger.info(
            "Drools tests completed",
            passed=result.passed,
            failed=result.failed,
            errors=result.errors,
        )

        return result

    except Exception as e:
        logger.exception("Drools test execution failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Test execution failed: {str(e)}",
        )

