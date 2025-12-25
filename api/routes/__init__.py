"""
API routes module.
Contains all route handlers organized by feature.
"""

from api.routes.ambiguity import router as ambiguity_router
from api.routes.auth import router as auth_router
from api.routes.documents import router as documents_router
from api.routes.extraction import router as extraction_router
from api.routes.generation import router as generation_router
from api.routes.health import router as health_router
from api.routes.simulation import router as simulation_router

__all__ = [
    "health_router",
    "auth_router",
    "documents_router",
    "extraction_router",
    "ambiguity_router",
    "generation_router",
    "simulation_router",
]

