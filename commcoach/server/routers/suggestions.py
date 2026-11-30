from fastapi import APIRouter

from server.api.deps import CurrentProfile, DbDep
from server.core.exceptions import NotFoundError
from server.schemas import SuggestionOut
from server.services import session as session_service
from server.services import suggestion as suggestion_service

router = APIRouter(prefix="/sessions/{session_id}/suggestion", tags=["suggestions"])


@router.get("", response_model=SuggestionOut)
def read_suggestion(session_id: int, profile: CurrentProfile, db: DbDep) -> SuggestionOut:
    """The feedback for one recording. Poll until `status` is "done" (or "failed")."""
    session_service.get_owned_session(db, profile, session_id)
    row = suggestion_service.get_for_session(db, session_id)
    if row is None:
        raise NotFoundError("This recording has not been finished yet")
    return SuggestionOut.from_model(row)
