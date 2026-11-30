"""Run the analysis of a stored recording by hand and print the feedback.

    python -m server.scripts.analyze_session 3            # analyse (or re-analyse) session 3
    python -m server.scripts.analyze_session 3 --fresh    # also transcribe the audio again

The server does this by itself when the app finishes a recording; use the script to try it
without the app, or to redo a recording whose analysis failed. A transcript saved by an
earlier attempt is reused unless you pass --fresh. Needs the same API keys as the server.
"""

import sys

from server.analysis.factory import build_pipeline
from server.core.log_setup import configure_logging
from server.db.init_db import init_db
from server.db.session import SessionLocal
from server.models import ListeningSession
from server.models.session_suggestion import SuggestionStatus
from server.services import suggestion as suggestion_service


def main(args: list[str]) -> int:
    fresh = "--fresh" in args
    ids = [arg for arg in args if arg.isdigit()]
    if len(ids) != 1 or len(args) != len(ids) + int(fresh):
        print(__doc__)
        return 2
    session_id = int(ids[0])

    configure_logging()
    init_db()
    pipeline = build_pipeline()
    if pipeline is None:
        print("Set the API keys first (see .env.example), then run this again.")
        return 1

    with SessionLocal() as db:
        if db.get(ListeningSession, session_id) is None:
            print(f"There is no session {session_id}. `python -m server.scripts.export_session` lists them.")
            return 1
        suggestion_service.reset_for_retry(db, session_id, discard_transcript=fresh)
    pipeline.run(session_id)

    with SessionLocal() as db:
        row = suggestion_service.get_for_session(db, session_id)
    if row is None or row.status != SuggestionStatus.DONE:
        print(f"Analysis failed: {row.error if row else 'unknown session'}")
        return 1
    print(row.suggestions)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
