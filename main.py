"""
Policy-to-Rules Generator Backend

Main entry point for the FastAPI application.
Converts policy documents (PDF, DOCX, HTML) into executable
decision logic (DMN & Drools) using AI-powered extraction.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from api.exceptions import register_exception_handlers
from api.middleware import configure_middleware
from api.routes import (
    health_router,
    documents_router,
    extraction_router,
    ambiguity_router,
    generation_router,
    lookup_router,
    regression_router,
    simulation_router,
    artifacts_router,
)
from config import settings, setup_logging, get_logger
from database import init_db, close_db
from services.storage import init_minio


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan context manager.
    Handles startup and shutdown events.
    """
    # Startup
    logger = get_logger(__name__)
    logger.info(
        "Starting application",
        app_name=settings.app_name,
        environment=settings.app_env,
        debug=settings.debug,
    )

    # Initialize database connection pool
    try:
        await init_db()
        logger.info("Database connection pool initialized")
    except Exception as e:
        logger.warning(
            "Failed to initialize database connection",
            error=str(e),
            hint="Database will be initialized on first request",
        )

    # Initialize MinIO storage
    try:
        init_minio()
        logger.info("MinIO storage initialized")
    except Exception as e:
        logger.warning(
            "Failed to initialize MinIO storage",
            error=str(e),
            hint="MinIO will be initialized on first request",
        )

    yield

    # Shutdown
    logger.info("Shutting down application")
    
    # Close database connections
    await close_db()
    logger.info("Database connections closed")


def create_application() -> FastAPI:
    """
    Create and configure the FastAPI application.

    Returns:
        Configured FastAPI application instance
    """
    # Setup logging first
    setup_logging(
        log_level=settings.log_level,
        json_logs=settings.app_env == "production",
    )

    # Create FastAPI app
    app = FastAPI(
        title="Policy-to-Rules Generator",
        description=(
            "AI-powered backend for converting policy documents into "
            "executable decision logic (DMN & Drools). Supports PDF, DOCX, "
            "and HTML documents with automatic rule extraction, ambiguity "
            "detection, and code generation."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # Configure middleware
    configure_middleware(app)

    # Register exception handlers
    register_exception_handlers(app)

    # Include routers
    app.include_router(health_router, prefix=settings.api_prefix)
    app.include_router(documents_router, prefix=settings.api_prefix)
    app.include_router(extraction_router, prefix=settings.api_prefix)
    app.include_router(ambiguity_router, prefix=settings.api_prefix)
    app.include_router(generation_router, prefix=settings.api_prefix)
    app.include_router(simulation_router, prefix=settings.api_prefix)
    app.include_router(regression_router, prefix=settings.api_prefix)
    app.include_router(lookup_router, prefix=settings.api_prefix)
    app.include_router(artifacts_router, prefix=settings.api_prefix)

    # Root redirect to docs
    @app.get("/", include_in_schema=False)
    async def root():
        return RedirectResponse(url="/docs")

    return app


# Create application instance
app = create_application()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )
