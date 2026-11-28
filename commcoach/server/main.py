from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Annotated, AsyncIterator

from fastapi import Depends, FastAPI, File, Header, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from server.config import DATA_DIR, MAX_CHUNK_BYTES
from server.database import Base, engine, get_db
from server.intentions import GENERAL_ADVICE, INTENTION_KEYS, INTENTIONS
from server.models import AudioChunk, ListeningSession, Profile, utcnow


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="CommCoach", lifespan=lifespan)

DbDep = Annotated[Session, Depends(get_db)]


# --------------------------------------------------------------------------
# Schemas
# --------------------------------------------------------------------------


class IntentionOut(BaseModel):
    key: str
    title: str
    tip: str


class CatalogOut(BaseModel):
    general_advice: list[str]
    intentions: list[IntentionOut]


class ProfileIn(BaseModel):
    intentions: list[str] = Field(default_factory=list, max_length=10)
    custom_intention: str | None = Field(default=None, max_length=500)
    consent: bool
    # When the user agreed on the phone, which may be long before the first upload.
    consent_at: datetime | None = None


class ProfileOut(BaseModel):
    intentions: list[str]
    custom_intention: str | None
    consent_at: str


class SessionStart(BaseModel):
    client_session_id: str = Field(min_length=8, max_length=64)
    mime_type: str = Field(default="audio/aac", max_length=100)
    started_at: datetime | None = None


class SessionEnd(BaseModel):
    ended_at: datetime | None = None


class SessionCreated(BaseModel):
    id: int


class SessionSummary(BaseModel):
    id: int
    started_at: str
    ended_at: str | None
    chunk_count: int
    size_bytes: int


# --------------------------------------------------------------------------
# Helpers and dependencies
# --------------------------------------------------------------------------


def _to_utc(value: datetime | None) -> datetime:
    """SQLite drops time zones, so everything is converted to UTC before it is stored."""
    if value is None:
        return utcnow()
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    return _to_utc(value).isoformat()


def _profile_out(profile: Profile) -> ProfileOut:
    return ProfileOut(
        intentions=list(profile.intentions),
        custom_intention=profile.custom_intention,
        consent_at=_iso(profile.consent_at),
    )


def require_client_id(x_client_id: Annotated[str | None, Header()] = None) -> str:
    if not x_client_id or len(x_client_id) > 64:
        raise HTTPException(status_code=401, detail="Missing client id")
    return x_client_id


ClientId = Annotated[str, Depends(require_client_id)]


def get_profile(db: DbDep, client_id: ClientId) -> Profile:
    profile = db.scalar(select(Profile).where(Profile.client_id == client_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile


CurrentProfile = Annotated[Profile, Depends(get_profile)]


def _owned_session(db: Session, profile: Profile, session_id: int) -> ListeningSession:
    listening = db.scalar(
        select(ListeningSession).where(
            ListeningSession.id == session_id,
            ListeningSession.profile_id == profile.id,
        )
    )
    if listening is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return listening


# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/intentions", response_model=CatalogOut)
def get_intentions() -> CatalogOut:
    return CatalogOut(
        general_advice=GENERAL_ADVICE,
        intentions=[IntentionOut(**item) for item in INTENTIONS],
    )


@app.get("/api/profile", response_model=ProfileOut)
def read_profile(profile: CurrentProfile) -> ProfileOut:
    return _profile_out(profile)


@app.put("/api/profile", response_model=ProfileOut)
def save_profile(body: ProfileIn, db: DbDep, client_id: ClientId) -> ProfileOut:
    keys = list(dict.fromkeys(body.intentions))
    if any(key not in INTENTION_KEYS for key in keys):
        raise HTTPException(status_code=422, detail="Unknown goal selected")
    custom = (body.custom_intention or "").strip() or None
    if not keys and not custom:
        raise HTTPException(status_code=422, detail="Choose a goal or describe your own")

    profile = db.scalar(select(Profile).where(Profile.client_id == client_id))
    if profile is None:
        if not body.consent:
            raise HTTPException(status_code=400, detail="Consent is required")
        profile = Profile(
            client_id=client_id,
            intentions=keys,
            custom_intention=custom,
            consent_at=_to_utc(body.consent_at),
        )
        db.add(profile)
    else:
        profile.intentions = keys
        profile.custom_intention = custom
    db.commit()
    return _profile_out(profile)


@app.post("/api/sessions", status_code=201, response_model=SessionCreated)
def start_session(body: SessionStart, profile: CurrentProfile, db: DbDep) -> SessionCreated:
    """Safe to repeat: the same client_session_id always returns the same session."""
    find_existing = select(ListeningSession.id).where(
        ListeningSession.profile_id == profile.id,
        ListeningSession.client_session_id == body.client_session_id,
    )
    existing = db.scalar(find_existing)
    if existing is not None:
        return SessionCreated(id=existing)

    listening = ListeningSession(
        profile_id=profile.id,
        client_session_id=body.client_session_id,
        mime_type=body.mime_type,
        started_at=_to_utc(body.started_at),
    )
    db.add(listening)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # a parallel retry created it first
        existing = db.scalar(find_existing)
        if existing is None:
            raise
        return SessionCreated(id=existing)
    return SessionCreated(id=listening.id)


@app.put("/api/sessions/{session_id}/chunks/{seq}", status_code=204)
def upload_chunk(
    session_id: int,
    seq: int,
    chunk: Annotated[UploadFile, File()],
    profile: CurrentProfile,
    db: DbDep,
) -> Response:
    if seq < 0:
        raise HTTPException(status_code=422, detail="Invalid chunk number")
    listening = _owned_session(db, profile, session_id)

    data = chunk.file.read(MAX_CHUNK_BYTES + 1)
    if len(data) > MAX_CHUNK_BYTES:
        raise HTTPException(status_code=413, detail="Chunk too large")
    if not data:
        raise HTTPException(status_code=400, detail="Empty chunk")

    already_stored = db.scalar(
        select(AudioChunk.id).where(
            AudioChunk.session_id == listening.id, AudioChunk.seq == seq
        )
    )
    if already_stored is None:
        db.add(AudioChunk(session_id=listening.id, seq=seq, size_bytes=len(data), data=data))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()  # a retry of the same chunk won the race; it is already stored
    return Response(status_code=204)


@app.post("/api/sessions/{session_id}/end", status_code=204)
def end_session(
    session_id: int, profile: CurrentProfile, db: DbDep, body: SessionEnd | None = None
) -> Response:
    listening = _owned_session(db, profile, session_id)
    if listening.ended_at is None:
        listening.ended_at = _to_utc(body.ended_at if body else None)
        db.commit()
    return Response(status_code=204)


@app.get("/api/sessions", response_model=list[SessionSummary])
def list_sessions(profile: CurrentProfile, db: DbDep) -> list[SessionSummary]:
    counts = (
        select(
            AudioChunk.session_id.label("session_id"),
            func.count(AudioChunk.id).label("chunk_count"),
            func.coalesce(func.sum(AudioChunk.size_bytes), 0).label("size_bytes"),
        )
        .group_by(AudioChunk.session_id)
        .subquery()
    )
    rows = db.execute(
        select(ListeningSession, counts.c.chunk_count, counts.c.size_bytes)
        .outerjoin(counts, counts.c.session_id == ListeningSession.id)
        .where(ListeningSession.profile_id == profile.id)
        .order_by(ListeningSession.started_at.desc(), ListeningSession.id.desc())
        .limit(20)
    ).all()
    return [
        SessionSummary(
            id=listening.id,
            started_at=_iso(listening.started_at),
            ended_at=_iso(listening.ended_at) if listening.ended_at else None,
            chunk_count=int(chunk_count or 0),
            size_bytes=int(size_bytes or 0),
        )
        for listening, chunk_count, size_bytes in rows
    ]
