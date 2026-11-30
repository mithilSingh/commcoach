"""Input and output schemas for recordings."""

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator

from server.utils.dates import iso


class SessionStart(BaseModel):
    client_session_id: str = Field(min_length=1, max_length=128)
    mime_type: str = Field(default="application/octet-stream", min_length=1, max_length=255)
    started_at: datetime | None = None

    @field_validator("client_session_id", "mime_type")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty")
        return value


class SessionEnd(BaseModel):
    ended_at: datetime | None = None


class SessionCreated(BaseModel):
    id: int


class SessionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    client_session_id: str
    mime_type: str
    started_at: str
    ended_at: str | None
    chunk_count: int
    size_bytes: int
    duration_seconds: float | None

    @classmethod
    def from_model(
        cls, listening: object, chunk_count: int, size_bytes: int
    ) -> "SessionSummary":
        started_at = listening.started_at  # type: ignore[attr-defined]
        ended_at = listening.ended_at  # type: ignore[attr-defined]
        duration: float | None = None
        if ended_at is not None and started_at is not None:
            start = started_at if started_at.tzinfo else started_at.replace(tzinfo=timezone.utc)
            end = ended_at if ended_at.tzinfo else ended_at.replace(tzinfo=timezone.utc)
            duration = max(0.0, (end - start).total_seconds())
        return cls(
            id=listening.id,  # type: ignore[attr-defined]
            client_session_id=listening.client_session_id,  # type: ignore[attr-defined]
            mime_type=listening.mime_type,  # type: ignore[attr-defined]
            started_at=iso(started_at),
            ended_at=iso(ended_at) if ended_at is not None else None,
            chunk_count=int(chunk_count),
            size_bytes=int(size_bytes),
            duration_seconds=duration,
        )
