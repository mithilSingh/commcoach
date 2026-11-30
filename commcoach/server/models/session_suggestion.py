from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from server.models.base import Base
from server.utils.dates import utcnow


class SuggestionStatus:
    """Where a recording is in the analysis. Plain strings, so the column stays readable in any DB tool."""

    PENDING = "pending"  # saved, waiting for a background worker
    PROCESSING = "processing"  # a worker is transcribing or writing feedback
    DONE = "done"  # `suggestions` holds the feedback
    FAILED = "failed"  # see `error`; re-run with `python -m server.scripts.analyze_session <id>`


class SessionSuggestion(Base):
    """The feedback for one recording (one listening session). At most one row per session."""

    __tablename__ = "session_suggestions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("listening_sessions.id"), unique=True, index=True
    )
    status: Mapped[str] = mapped_column(String(16), default=SuggestionStatus.PENDING, index=True)
    # Kept so a failed feedback step can be retried without paying for speech-to-text again.
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The feedback text shown to the user: where they went wrong and what to say instead.
    suggestions: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Why the last attempt failed. For the operator; never sent to the app.
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
