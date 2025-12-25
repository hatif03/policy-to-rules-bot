"""
Health check endpoints for the Policy-to-Rules Generator.
Provides liveness and readiness probes for container orchestration.
"""

import time
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from config import settings, get_logger
from database.connection import check_database_health
from services.storage.minio_client import check_minio_health

router = APIRouter(prefix="/health", tags=["Health"])
logger = get_logger(__name__)


class ServiceStatus(BaseModel):
    """Status of an individual service component."""

    name: str = Field(..., description="Name of the service component")
    status: str = Field(..., description="Status: healthy, unhealthy, or degraded")
    latency_ms: float | None = Field(None, description="Response latency in milliseconds")
    details: dict[str, Any] | None = Field(None, description="Additional status details")


class HealthResponse(BaseModel):
    """Health check response model."""

    status: str = Field(..., description="Overall health status")
    timestamp: str = Field(..., description="ISO format timestamp")
    version: str = Field(default="1.0.0", description="Application version")
    environment: str = Field(..., description="Application environment")
    services: list[ServiceStatus] = Field(
        default_factory=list, description="Individual service statuses"
    )


class LivenessResponse(BaseModel):
    """Simple liveness probe response."""

    status: str = Field(default="alive", description="Liveness status")
    timestamp: str = Field(..., description="ISO format timestamp")


class ReadinessResponse(BaseModel):
    """Readiness probe response."""

    status: str = Field(..., description="Readiness status: ready or not_ready")
    timestamp: str = Field(..., description="ISO format timestamp")
    checks: dict[str, bool] = Field(
        default_factory=dict, description="Individual readiness checks"
    )


@router.get(
    "",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Health Check",
    description="Comprehensive health check endpoint with service status details.",
)
async def health_check() -> HealthResponse:
    """
    Perform a comprehensive health check of the application.

    Returns service status for all components including database,
    storage, and LLM provider connectivity.
    """
    logger.info("Health check requested")

    services: list[ServiceStatus] = [
        ServiceStatus(
            name="api",
            status="healthy",
            details={"version": "1.0.0"},
        ),
    ]

    # Check database health
    start_time = time.perf_counter()
    db_healthy, db_error = await check_database_health()
    db_latency = (time.perf_counter() - start_time) * 1000

    services.append(
        ServiceStatus(
            name="database",
            status="healthy" if db_healthy else "unhealthy",
            latency_ms=round(db_latency, 2),
            details={"error": db_error} if db_error else None,
        )
    )

    # Check MinIO health
    start_time = time.perf_counter()
    minio_healthy, minio_error = await check_minio_health()
    minio_latency = (time.perf_counter() - start_time) * 1000

    services.append(
        ServiceStatus(
            name="storage",
            status="healthy" if minio_healthy else "unhealthy",
            latency_ms=round(minio_latency, 2),
            details={"error": minio_error} if minio_error else None,
        )
    )

    # Determine overall status
    overall_status = "healthy"
    for service in services:
        if service.status == "unhealthy":
            overall_status = "unhealthy"
            break
        elif service.status == "degraded" and overall_status == "healthy":
            overall_status = "degraded"

    return HealthResponse(
        status=overall_status,
        timestamp=datetime.now(timezone.utc).isoformat(),
        version="1.0.0",
        environment=settings.app_env,
        services=services,
    )


@router.get(
    "/live",
    response_model=LivenessResponse,
    status_code=status.HTTP_200_OK,
    summary="Liveness Probe",
    description="Simple liveness probe for container orchestration.",
)
async def liveness_probe() -> LivenessResponse:
    """
    Simple liveness probe.

    Returns 200 if the application is running.
    Used by Kubernetes/container orchestrators to determine if
    the container needs to be restarted.
    """
    return LivenessResponse(
        status="alive",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    status_code=status.HTTP_200_OK,
    summary="Readiness Probe",
    description="Readiness probe to check if the application is ready to receive traffic.",
)
async def readiness_probe() -> ReadinessResponse:
    """
    Readiness probe to check if the application is ready.

    Checks all required services and returns ready status.
    Used by Kubernetes/container orchestrators to determine if
    the container should receive traffic.
    """
    # Check database
    db_healthy, _ = await check_database_health()

    # Check MinIO
    minio_healthy, _ = await check_minio_health()

    checks: dict[str, bool] = {
        "api": True,
        "database": db_healthy,
        "storage": minio_healthy,
        # Additional checks will be added as services are implemented:
        # "llm": False,
    }

    # All checks must pass for ready status
    is_ready = all(checks.values())

    return ReadinessResponse(
        status="ready" if is_ready else "not_ready",
        timestamp=datetime.now(timezone.utc).isoformat(),
        checks=checks,
    )

