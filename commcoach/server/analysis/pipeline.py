"""The whole analysis of one recording: stored chunks -> audio -> text -> LLM feedback -> database."""

import logging
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.analysis.audio import extract_speech_audio
from server.analysis.errors import AnalysisError
from server.analysis.feedback import FeedbackProvider, build_prompt, describe_goals
from server.analysis.transcribe import Transcriber
from server.db.session import SessionLocal
from server.models import AudioChunk, ListeningSession, Profile
from server.services import suggestion as suggestion_service

log = logging.getLogger("commcoach.analysis")

# Below this many words there is nothing to coach. Speech recognition also tends to invent
# a few words out of silence, so this avoids paying an LLM to critique them.
MIN_WORDS = 15
NOT_ENOUGH_SPEECH = (
    "There was not enough speech in this recording to give feedback. "
    "Try again with a longer conversation."
)


class AnalysisPipeline:
    def __init__(
        self,
        transcriber: Transcriber,
        feedback: FeedbackProvider,
        *,
        session_factory: Callable[[], Session] = SessionLocal,
        ffmpeg_path: str = "ffmpeg",
        segment_seconds: int = 600,
    ) -> None:
        self._transcriber = transcriber
        self._feedback = feedback
        self._session_factory = session_factory
        self._ffmpeg_path = ffmpeg_path
        self._segment_seconds = segment_seconds

    def run(self, session_id: int) -> None:
        """Analyse one recording and store the outcome. Never raises: a failure is saved as `failed`.

        Safe to call twice for the same recording; only the call that claims the job does the work.
        No database session is held open while waiting on ffmpeg, speech-to-text or the LLM,
        so this never gets in the way of the endpoints that receive audio.
        """
        with self._session_factory() as db:
            if not suggestion_service.claim(db, session_id):
                return
        started = time.monotonic()
        try:
            suggestions = self._analyse(session_id)
        except Exception as exc:  # noqa: BLE001 - whatever goes wrong must end up in the table
            log.error("Analysis of session %s failed: %s", session_id, exc, exc_info=not isinstance(exc, AnalysisError))
            with self._session_factory() as db:
                suggestion_service.mark_failed(db, session_id, f"{type(exc).__name__}: {exc}")
            return
        with self._session_factory() as db:
            suggestion_service.mark_done(db, session_id, suggestions)
        log.info("Analysis of session %s finished in %.1fs", session_id, time.monotonic() - started)

    def _analyse(self, session_id: int) -> str:
        with self._session_factory() as db:
            goals = self._load_goals(db, session_id)
            row = suggestion_service.get_for_session(db, session_id)
            transcript = row.transcript if row else None

        if not transcript:
            with tempfile.TemporaryDirectory(prefix="commcoach-") as work:
                work_dir = Path(work)
                recording = self._write_recording(session_id, work_dir / "recording.aac")
                pieces = extract_speech_audio(
                    recording,
                    work_dir,
                    ffmpeg_path=self._ffmpeg_path,
                    segment_seconds=self._segment_seconds,
                )
                transcript = self._transcriber.transcribe(pieces)
            # Saved straight away: if the LLM step fails, a retry skips the paid transcription.
            with self._session_factory() as db:
                suggestion_service.save_transcript(db, session_id, transcript)

        if len(transcript.split()) < MIN_WORDS:
            return NOT_ENOUGH_SPEECH
        system, user = build_prompt(goals, transcript)
        return self._feedback.generate(system=system, user=user)

    @staticmethod
    def _load_goals(db: Session, session_id: int) -> list[str]:
        row = db.execute(
            select(Profile.intentions, Profile.custom_intention)
            .join(ListeningSession, ListeningSession.profile_id == Profile.id)
            .where(ListeningSession.id == session_id)
        ).first()
        if row is None:
            raise AnalysisError(f"Session {session_id} does not exist")
        return describe_goals(list(row.intentions or []), row.custom_intention)

    def _write_recording(self, session_id: int, destination: Path) -> Path:
        """Join the stored chunks into one audio file, reading one chunk at a time."""
        with self._session_factory() as db:
            seqs = list(
                db.scalars(
                    select(AudioChunk.seq)
                    .where(AudioChunk.session_id == session_id)
                    .order_by(AudioChunk.seq)
                )
            )
        if not seqs:
            raise AnalysisError("No audio was stored for this session")
        missing = set(range(seqs[-1] + 1)) - set(seqs)
        if missing:
            log.warning("Session %s is missing chunk numbers %s", session_id, sorted(missing))
        with destination.open("wb") as out:
            for seq in seqs:
                with self._session_factory() as db:  # short sessions: no long-lived read lock
                    data = db.scalar(
                        select(AudioChunk.data).where(
                            AudioChunk.session_id == session_id, AudioChunk.seq == seq
                        )
                    )
                out.write(data or b"")
        return destination
