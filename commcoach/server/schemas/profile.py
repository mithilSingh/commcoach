"""Input and output schemas for the current user's profile."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from server.utils.dates import iso


class ProfileIn(BaseModel):
    intentions: list[str] = Field(default_factory=list, max_length=30)
    custom_intention: str | None = Field(default=None, max_length=2000)
    consent: bool = False
    consent_at: datetime | None = None

    @field_validator("intentions")
    @classmethod
    def clean_intentions(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in values:
            value = raw.strip()
            if value and value not in seen:
                seen.add(value)
                cleaned.append(value)
        return cleaned

    @field_validator("custom_intention")
    @classmethod
    def clean_custom_intention(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class ProfileOut(BaseModel):
    id: int
    intentions: list[str]
    custom_intention: str | None
    consent: bool
    consent_at: str | None
    created_at: str
    updated_at: str

    @classmethod
    def from_model(cls, profile: object) -> "ProfileOut":
        # Read fields explicitly instead of exposing internal ORM/session details.
        return cls(
            id=profile.id,  # type: ignore[attr-defined]
            intentions=list(profile.intentions or []),  # type: ignore[attr-defined]
            custom_intention=profile.custom_intention,  # type: ignore[attr-defined]
            consent=bool(profile.consent),  # type: ignore[attr-defined]
            consent_at=iso(profile.consent_at) if profile.consent_at else None,  # type: ignore[attr-defined]
            created_at=iso(profile.created_at),  # type: ignore[attr-defined]
            updated_at=iso(profile.updated_at),  # type: ignore[attr-defined]
        )
