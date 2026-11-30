"""Database tables.

Importing this package imports every model, which registers all tables on
`Base.metadata`. Anything that needs the full schema (table creation, migrations)
should therefore `import server.models`.
"""

from server.models.audio_chunk import AudioChunk
from server.models.base import Base
from server.models.listening_session import ListeningSession
from server.models.profile import Profile
from server.models.session_suggestion import SessionSuggestion

__all__ = ["AudioChunk", "Base", "ListeningSession", "Profile", "SessionSuggestion"]
