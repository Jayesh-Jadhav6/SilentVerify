from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from passive_captcha_ml.features import Events

from ..db import get_session
from ..models import Assessment
from ..schemas import AssessRequest, AssessResponse
from ..scoring import HUMAN_THRESHOLD, hash_ip, score_events

router = APIRouter(prefix="/api/v1")


@router.post("/assess", response_model=AssessResponse)
def assess(
    body: AssessRequest, request: Request, session: Annotated[Session, Depends(get_session)]
) -> AssessResponse:
    settings = request.app.state.settings
    model = request.app.state.model
    client_ip = request.client.host if request.client else None

    if not request.app.state.assess_limiter.allow(client_ip or "unknown"):
        raise HTTPException(status_code=429, detail="Too many requests, try again in a minute")

    events = body.events.model_dump()
    events["moves"] = events["moves"][-settings.max_moves:]
    score, features = score_events(
        model, Events(events["moves"], events["clicks"], events["scrolls"], body.page_ms)
    )

    row = Assessment(
        score=score,
        model_version=model.metadata["version"],
        features=features,
        raw_events={**events, "page_ms": body.page_ms, "meta": body.meta.model_dump()},
        ip_hash=hash_ip(client_ip, settings.ip_hash_salt),
        user_agent=body.meta.ua,
        label_source="volunteer" if body.collect else None,
    )
    session.add(row)
    session.commit()

    return AssessResponse(
        assessment_id=row.id,
        score=score,
        label="human" if score >= HUMAN_THRESHOLD else "bot",
    )
