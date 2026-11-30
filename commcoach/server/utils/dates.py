"""Timezone-aware date helpers shared by models and API schemas."""

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Return the current UTC time as a timezone-aware datetime."""
    return datetime.now(timezone.utc)


def iso(value: datetime | None) -> str:
    """Return a normalized ISO-8601 UTC timestamp.

    SQLite can return a naive datetime even for a timezone-aware column, so naive
    values are treated as UTC rather than causing response serialization to fail.
    """
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    else:
        value = value.astimezone(timezone.utc)
    return value.isoformat().replace("+00:00", "Z")
