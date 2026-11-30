"""Create the configured database and register all SQLAlchemy models."""

from pathlib import Path

from sqlalchemy.engine import make_url

from server.core.config import settings
from server.db.session import engine


def init_db() -> None:
    """Create database parent directories and all tables if they do not exist."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    url = make_url(settings.database_url)
    if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
        Path(url.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

    # Import package before create_all so every table is registered on Base.metadata.
    import server.models  # noqa: F401
    from server.models.base import Base

    Base.metadata.create_all(bind=engine)
