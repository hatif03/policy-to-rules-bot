"""
Middleware for the FastAPI application.
Includes request ID injection, logging, and CORS handling.
"""

import time
import uuid
from typing import Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from config import get_logger, bind_context, clear_context

logger = get_logger(__name__)


class RequestContextMiddleware(BaseHTTPMiddleware):
    """
    Middleware to add request context (request ID, timing) to each request.
    Enables request tracing and structured logging.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Generate or extract request ID
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request.state.request_id = request_id

        # Start timing
        start_time = time.perf_counter()

        # Bind context for structured logging
        bind_context(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )

        try:
            # Log request
            logger.info(
                "Request started",
                query_params=dict(request.query_params),
            )

            # Process request
            response = await call_next(request)

            # Calculate duration
            duration_ms = (time.perf_counter() - start_time) * 1000

            # Add headers to response
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Response-Time-MS"] = f"{duration_ms:.2f}"

            # Log response
            logger.info(
                "Request completed",
                status_code=response.status_code,
                duration_ms=round(duration_ms, 2),
            )

            return response

        except Exception as e:
            duration_ms = (time.perf_counter() - start_time) * 1000
            logger.exception(
                "Request failed",
                duration_ms=round(duration_ms, 2),
                error=str(e),
            )
            raise

        finally:
            # Clear context after request
            clear_context()


def configure_cors(app: FastAPI, allowed_origins: list[str] | None = None) -> None:
    """
    Configure CORS middleware for the application.

    Args:
        app: FastAPI application instance
        allowed_origins: List of allowed origins (defaults to ["*"] in development)
    """
    if allowed_origins is None:
        # Default to allowing all origins in development
        # In production, this should be restricted
        allowed_origins = ["*"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Response-Time-MS"],
    )


def configure_middleware(app: FastAPI) -> None:
    """
    Configure all middleware for the application.

    Args:
        app: FastAPI application instance
    """
    # Add request context middleware
    app.add_middleware(RequestContextMiddleware)

    # Configure CORS
    configure_cors(app)

