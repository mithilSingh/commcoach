"""Reusable FastAPI dependencies. Import the `Annotated` aliases at the bottom of each block."""

from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from server.analysis.worker import AnalysisWorker
from server.core.exceptions import NotFoundError, UnauthorizedError
from server.db.session import get_db
from server.models import Profile
from server.services import profile as profile_service

DbDep = Annotated[Session, Depends(get_db)]


def require_client_id(x_client_id: Annotated[str | None, Header()] = None) -> str:
    """The app identifies itself with an X-Client-Id header on every request."""
    if not x_client_id or len(x_client_id) > 64:
        raise UnauthorizedError("Missing client id")
    return x_client_id


ClientId = Annotated[str, Depends(require_client_id)]


def get_current_profile(db: DbDep, client_id: ClientId) -> Profile:
    profile = profile_service.get_by_client_id(db, client_id)
    if profile is None:
        raise NotFoundError("Profile not found")
    return profile


CurrentProfile = Annotated[Profile, Depends(get_current_profile)]


def get_analysis_worker(request: Request) -> AnalysisWorker | None:
    """The background analysis worker, or None when no API keys are configured."""
    return getattr(request.app.state, "analysis_worker", None)


AnalysisWorkerDep = Annotated[AnalysisWorker | None, Depends(get_analysis_worker)]
