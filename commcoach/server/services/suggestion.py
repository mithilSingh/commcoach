"""Reading and updating the feedback row of a recording.

Every status change is a single UPDATE, so the API threads and the background workers can
share the table without stepping on each other.
"""

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from server.models import SessionSuggestion
from server.models.session_suggestion import SuggestionStatus

MAX_ERROR_CHARS = 1000


def get_for_session(db: Session, session_id: int) -> SessionSuggestion | None:
    return db.scalar(select(SessionSuggestion).where(SessionSuggestion.session_id == session_id))


def request_analysis(db: Session, session_id: int) -> bool:
    """Make sure the recording has a feedback row. True only for the call that created it.

    Safe to repeat: the app may send "end" more than once, and only the first call
    should start an analysis.
    """
    if get_for_session(db, session_id) is not None:
        return False
    db.add(SessionSuggestion(session_id=session_id, status=SuggestionStatus.PENDING))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # a parallel "end" created it first
        return False
    return True


def claim(db: Session, session_id: int) -> bool:
    """Move pending -> processing. True means this caller owns the job; False means someone else does."""
    result = db.execute(
        update(SessionSuggestion)
        .where(
            SessionSuggestion.session_id == session_id,
            SessionSuggestion.status == SuggestionStatus.PENDING,
        )
        .values(status=SuggestionStatus.PROCESSING, error=None)
    )
    db.commit()
    return result.rowcount == 1


def save_transcript(db: Session, session_id: int, transcript: str) -> None:
    db.execute(
        update(SessionSuggestion)
        .where(SessionSuggestion.session_id == session_id)
        .values(transcript=transcript)
    )
    db.commit()


def mark_done(db: Session, session_id: int, suggestions: str) -> None:
    db.execute(
        update(SessionSuggestion)
        .where(SessionSuggestion.session_id == session_id)
        .values(status=SuggestionStatus.DONE, suggestions=suggestions, error=None)
    )
    db.commit()


def mark_failed(db: Session, session_id: int, error: str) -> None:
    db.execute(
        update(SessionSuggestion)
        .where(SessionSuggestion.session_id == session_id)
        .values(status=SuggestionStatus.FAILED, error=error[:MAX_ERROR_CHARS])
    )
    db.commit()


def reset_for_retry(db: Session, session_id: int, *, discard_transcript: bool = False) -> None:
    """Put a recording back in the queue (creating its row if needed). Used by the command-line script."""
    request_analysis(db, session_id)
    values: dict[str, object] = {"status": SuggestionStatus.PENDING, "error": None}
    if discard_transcript:
        values["transcript"] = None
    db.execute(
        update(SessionSuggestion).where(SessionSuggestion.session_id == session_id).values(**values)
    )
    db.commit()


def recover_unfinished(db: Session) -> list[int]:
    """At server start-up: requeue work a restart interrupted. Returns session ids, oldest first.

    Anything still marked "processing" belongs to a previous run of the server, because
    background workers live and die with the server process.
    """
    db.execute(
        update(SessionSuggestion)
        .where(SessionSuggestion.status == SuggestionStatus.PROCESSING)
        .values(status=SuggestionStatus.PENDING)
    )
    db.commit()
    return list(
        db.scalars(
            select(SessionSuggestion.session_id)
            .where(SessionSuggestion.status == SuggestionStatus.PENDING)
            .order_by(SessionSuggestion.id)
        )
    )
