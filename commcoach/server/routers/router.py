"""The central router. Every URL the server exposes is routed from here.

To add an endpoint group: create a module in this folder that exposes `router`,
import it below and include it.
"""

from fastapi import APIRouter

from server.core.config import settings
from server.routers import chunks, health, intentions, profile, sessions, suggestions

api_router = APIRouter(prefix=settings.api_prefix)

api_router.include_router(health.router)
api_router.include_router(intentions.router)
api_router.include_router(profile.router)
api_router.include_router(sessions.router)
api_router.include_router(chunks.router)
api_router.include_router(suggestions.router)
