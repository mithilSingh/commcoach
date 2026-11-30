"""Read-only endpoint for the supported communication-goal catalogue."""

from fastapi import APIRouter

from server.constants.intentions import INTENTIONS
from server.schemas.intention import CatalogOut

router = APIRouter(prefix="/intentions", tags=["intentions"])


@router.get("", response_model=CatalogOut)
def read_intentions() -> CatalogOut:
    return CatalogOut(intentions=INTENTIONS)
