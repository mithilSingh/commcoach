"""Response schemas for the communication-goal catalogue."""

from pydantic import BaseModel, ConfigDict, Field


class IntentionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    title: str
    tip: str


class CatalogOut(BaseModel):
    intentions: list[IntentionOut] = Field(default_factory=list)
