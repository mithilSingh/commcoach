"""Create and update the profile associated with a client id."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.models import Profile
from server.utils.dates import utcnow


def get_by_client_id(db: Session, client_id: str) -> Profile | None:
    return db.scalar(select(Profile).where(Profile.client_id == client_id))


def save_profile(
    db: Session,
    client_id: str,
    *,
    intentions: list[str],
    custom_intention: str | None,
    consent: bool,
    consent_at: datetime | None = None,
) -> Profile:
    """Upsert a profile, preserving the original consent timestamp on unchanged consent."""
    profile = get_by_client_id(db, client_id)
    was_consented = bool(profile and profile.consent)
    if profile is None:
        profile = Profile(client_id=client_id)
        db.add(profile)

    normalized_intentions = list(dict.fromkeys(
        str(item).strip() for item in intentions if str(item).strip()
    ))
    profile.intentions = normalized_intentions
    profile.custom_intention = custom_intention.strip() if custom_intention and custom_intention.strip() else None
    profile.consent = bool(consent)
    if consent:
        profile.consent_at = consent_at or (profile.consent_at if was_consented else None) or utcnow()
    else:
        profile.consent_at = None

    db.commit()
    db.refresh(profile)
    return profile
