import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Point(BaseModel):
    # NaN/Infinity parse from JSON but Postgres JSONB rejects them; refuse them here (422).
    model_config = ConfigDict(allow_inf_nan=False)

    x: float
    y: float
    t: float


class ScrollPoint(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    y: float
    t: float


class EventsIn(BaseModel):
    moves: list[Point] = []
    clicks: list[Point] = []
    scrolls: list[ScrollPoint] = []


class MetaIn(BaseModel):
    ua: str | None = Field(default=None, max_length=512)
    lang: str | None = Field(default=None, max_length=35)
    screen_w: int | None = Field(default=None, ge=0, le=20_000)
    screen_h: int | None = Field(default=None, ge=0, le=20_000)


class AssessRequest(BaseModel):
    # Unknown fields (e.g. a client-sent "label" or "score") are dropped, never trusted.
    model_config = ConfigDict(extra="ignore")

    events: EventsIn
    meta: MetaIn = MetaIn()
    page_ms: int = Field(ge=0, le=86_400_000)
    # Set by the demo's "help train the model" link. Only tags the row as a candidate
    # training example; it never affects the score.
    collect: bool = False


class AssessResponse(BaseModel):
    assessment_id: uuid.UUID
    score: float
    label: Literal["human", "bot"]
