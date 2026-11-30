from fastapi import APIRouter

from server.api.deps import ClientId, CurrentProfile, DbDep
from server.schemas import ProfileIn, ProfileOut
from server.services import profile as profile_service

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=ProfileOut)
def read_profile(profile: CurrentProfile) -> ProfileOut:
    return ProfileOut.from_model(profile)


@router.put("", response_model=ProfileOut)
def save_profile(body: ProfileIn, db: DbDep, client_id: ClientId) -> ProfileOut:
    profile = profile_service.save_profile(
        db,
        client_id,
        intentions=body.intentions,
        custom_intention=body.custom_intention,
        consent=body.consent,
        consent_at=body.consent_at,
    )
    return ProfileOut.from_model(profile)
