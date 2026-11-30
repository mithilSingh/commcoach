from typing import TYPE_CHECKING

from pydantic import BaseModel

from server.utils.dates import iso

if TYPE_CHECKING:
    from server.models import SessionSuggestion


class SuggestionOut(BaseModel):
    session_id: int
    # "pending" and "processing" mean check again later; "done" means `suggestions` is filled in.
    status: str
    suggestions: str | None
    updated_at: str

    @classmethod
    def from_model(cls, row: "SessionSuggestion") -> "SuggestionOut":
        return cls(
            session_id=row.session_id,
            status=row.status,
            suggestions=row.suggestions,
            updated_at=iso(row.updated_at),
        )
