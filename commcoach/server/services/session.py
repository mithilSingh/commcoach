"""Ownership-aware CRUD operations for listening sessions."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from server.core.exceptions import BadRequestError, NotFoundError
from server.models import AudioChunk, ListeningSession, Profile
from server.utils.dates import utcnow


def start_session(
    db: Session,
    profile: Profile,
    *,
    client_session_id: str,
    mime_type: str,
    started_at: datetime | None = None,
) -> int:
    """Create a session or return the existing id for an idempotent client retry."""
    client_session_id = client_session_id.strip()
    mime_type = (mime_type or "application/octet-stream").strip()
    if not client_session_id or len(client_session_id) > 128:
        raise BadRequestError("client_session_id must contain 1–128 characters")
    if not mime_type or len(mime_type) > 255:
        raise BadRequestError("mime_type must contain 1–255 characters")

    existing = db.scalar(
        select(ListeningSession).where(
            ListeningSession.profile_id == profile.id,
            ListeningSession.client_session_id == client_session_id,
        )
    )
    if existing is not None:
        return existing.id

    session = ListeningSession(
        profile_id=profile.id,
        client_session_id=client_session_id,
        mime_type=mime_type,
        started_at=started_at or utcnow(),
    )
    db.add(session)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # A duplicate request may have won the race after our initial SELECT.
        existing = db.scalar(
            select(ListeningSession).where(
                ListeningSession.profile_id == profile.id,
                ListeningSession.client_session_id == client_session_id,
            )
        )
        if existing is None:
            raise
        return existing.id
    db.refresh(session)
    return session.id


def get_owned_session(db: Session, profile: Profile, session_id: int) -> ListeningSession:
    """Return only a session owned by the requesting profile; hide other users' ids."""
    session = db.scalar(
        select(ListeningSession).where(
            ListeningSession.id == session_id,
            ListeningSession.profile_id == profile.id,
        )
    )
    if session is None:
        raise NotFoundError("Recording not found")
    return session


def end_session(
    db: Session,
    profile: Profile,
    session_id: int,
    ended_at: datetime | None = None,
) -> ListeningSession:
    session = get_owned_session(db, profile, session_id)
    if session.ended_at is not None:
        return session  # duplicate end requests are safe

    end_time = ended_at or utcnow()
    start_time = session.started_at
    if start_time.tzinfo is None and end_time.tzinfo is not None:
        start_time = start_time.replace(tzinfo=end_time.tzinfo)
    elif start_time.tzinfo is not None and end_time.tzinfo is None:
        end_time = end_time.replace(tzinfo=start_time.tzinfo)
    if end_time < start_time:
        raise BadRequestError("ended_at cannot be earlier than started_at")

    session.ended_at = end_time
    db.commit()
    db.refresh(session)
    return session


def list_sessions_with_stats(
    db: Session, profile: Profile
) -> list[tuple[ListeningSession, int, int]]:
    """Return newest-first sessions with uploaded-chunk counts and total byte sizes."""
    chunk_count = func.count(AudioChunk.id)
    size_bytes = func.coalesce(func.sum(func.length(AudioChunk.data)), 0)
    rows = db.execute(
        select(ListeningSession, chunk_count, size_bytes)
        .outerjoin(AudioChunk, AudioChunk.session_id == ListeningSession.id)
        .where(ListeningSession.profile_id == profile.id)
        .group_by(ListeningSession.id)
        .order_by(ListeningSession.started_at.desc(), ListeningSession.id.desc())
    ).all()
    return [(session, int(count or 0), int(size or 0)) for session, count, size in rows]
