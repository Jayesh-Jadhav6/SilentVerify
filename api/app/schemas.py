import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Point(BaseModel):
    x: float
    y: float
    t: float


class ScrollPoint(BaseModel):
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


class AssessResponse(BaseModel):
    assessment_id: uuid.UUID
    score: float
    label: Literal["human", "bot"]
