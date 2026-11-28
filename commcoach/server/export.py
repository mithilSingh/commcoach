"""Rebuild a recording from the database.

    python -m server.export                  # list sessions
    python -m server.export 3 session3.aac   # save session 3 as a playable file
"""

import sys
from pathlib import Path

from sqlalchemy import select

from server.database import SessionLocal
from server.models import AudioChunk, ListeningSession


def main(args: list[str]) -> int:
    with SessionLocal() as db:
        if not args:
            for item in db.scalars(select(ListeningSession).order_by(ListeningSession.id)):
                print(f"{item.id}\t{item.started_at}\t{item.mime_type}")
            return 0
        if len(args) != 2 or not args[0].isdigit():
            print(__doc__)
            return 2

        chunks = db.scalars(
            select(AudioChunk)
            .where(AudioChunk.session_id == int(args[0]))
            .order_by(AudioChunk.seq)
        ).all()
        if not chunks:
            print("No audio stored for that session.")
            return 1

        Path(args[1]).write_bytes(b"".join(chunk.data for chunk in chunks))
        missing = sorted(set(range(chunks[-1].seq + 1)) - {chunk.seq for chunk in chunks})
        print(f"Wrote {len(chunks)} chunks to {args[1]}")
        if missing:
            print(f"Warning: missing chunk numbers {missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
