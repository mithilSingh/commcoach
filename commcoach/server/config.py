import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))

# Local default is SQLite. For Azure/AWS set DATABASE_URL to a PostgreSQL
# (or other SQLAlchemy-supported) URL; no code changes are needed.
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(DATA_DIR / 'commcoach.db').as_posix()}")

MAX_CHUNK_MB = int(os.getenv("MAX_CHUNK_MB", "25"))
MAX_CHUNK_BYTES = MAX_CHUNK_MB * 1024 * 1024
