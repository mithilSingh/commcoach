from fastapi import APIRouter, Response

from server.api.deps import AnalysisWorkerDep, CurrentProfile, DbDep
from server.schemas import SessionCreated, SessionEnd, SessionStart, SessionSummary
from server.services import session as session_service
from server.services import suggestion as suggestion_service

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post("", status_code=201, response_model=SessionCreated)
def start_session(body: SessionStart, profile: CurrentProfile, db: DbDep) -> SessionCreated:
    """Safe to repeat: the same client_session_id always returns the same session."""
    session_id = session_service.start_session(
        db,
        profile,
        client_session_id=body.client_session_id,
        mime_type=body.mime_type,
        started_at=body.started_at,
    )
    return SessionCreated(id=session_id)


@router.post("/{session_id}/end", status_code=204)
def end_session(
    session_id: int,
    profile: CurrentProfile,
    db: DbDep,
    worker: AnalysisWorkerDep,
    body: SessionEnd | None = None,
) -> Response:
    session_service.end_session(db, profile, session_id, body.ended_at if body else None)
    # The app sends "end" only after the last chunk has been accepted, so the recording is
    # complete. Queue its analysis and answer at once; a background thread does the work.
    if suggestion_service.request_analysis(db, session_id) and worker is not None:
        worker.submit(session_id)
    return Response(status_code=204)


@router.get("", response_model=list[SessionSummary])
def list_sessions(profile: CurrentProfile, db: DbDep) -> list[SessionSummary]:
    rows = session_service.list_sessions_with_stats(db, profile)
    return [
        SessionSummary.from_model(listening, chunk_count, size_bytes)
        for listening, chunk_count, size_bytes in rows
    ]
