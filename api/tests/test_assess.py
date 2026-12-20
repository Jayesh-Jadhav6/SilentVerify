import uuid

import pytest
from conftest import make_settings
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Base
from app.main import create_app
from app.models import Assessment
from app.scoring import hash_ip

URL = "/api/v1/assess"


def bot_like_body() -> dict:
    return {"events": {"moves": [], "clicks": [], "scrolls": []}, "page_ms": 500}


def human_like_body() -> dict:
    moves = [{"x": 100 + i * 3, "y": 200 + (i % 7), "t": i * 16} for i in range(150)]
    return {
        "events": {"moves": moves, "clicks": [{"x": 550, "y": 205, "t": 2600}],
                   "scrolls": [{"y": 120, "t": 1500}]},
        "meta": {"ua": "Mozilla/5.0 test", "lang": "en-GB", "screen_w": 1536, "screen_h": 864},
        "page_ms": 9000,
    }


def test_assess_stores_and_returns_score(client, session):
    r = client.post(URL, json=human_like_body())
    assert r.status_code == 200
    body = r.json()
    assert 0.0 <= body["score"] <= 1.0
    assert body["label"] in ("human", "bot")
    stored = session.get(Assessment, uuid.UUID(body["assessment_id"]))
    assert stored is not None
    assert stored.score == body["score"]
    assert stored.model_version.startswith("baseline")
    assert stored.features["mouse_count"] == 150
    assert stored.user_agent == "Mozilla/5.0 test"
    assert stored.ip_hash == hash_ip("testclient", "test-salt") and stored.ip_hash != "testclient"


def test_client_label_ignored(client, session):
    honest = client.post(URL, json=bot_like_body()).json()
    lying = client.post(
        URL, json=bot_like_body() | {"label": "human", "score": 1.0, "prediction": "human"}
    ).json()
    assert honest["label"] == "bot"
    assert lying["label"] == "bot" and lying["score"] == honest["score"]
    stored = session.get(Assessment, uuid.UUID(lying["assessment_id"]))
    assert stored.label_source is None


def test_empty_session_scores(client):
    r = client.post(URL, json={"events": {}, "page_ms": 0})
    assert r.status_code == 200
    assert 0.0 <= r.json()["score"] <= 1.0


def test_body_too_large_413(client):
    r = client.post(URL, content=b"{" + b" " * 300_000 + b"}",
                    headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_body_too_large_without_content_length_413(client):
    def chunks():
        yield b"{" + b" " * 300_000 + b"}"
    r = client.post(URL, content=chunks(), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_moves_truncated(client, session):
    body = {"events": {"moves": [{"x": i % 500, "y": 1, "t": i} for i in range(5000)]},
            "page_ms": 5000}
    r = client.post(URL, json=body)
    assert r.status_code == 200
    stored = session.scalars(select(Assessment)).one()
    assert len(stored.raw_events["moves"]) == 2000
    assert stored.raw_events["moves"][0]["t"] == 3000  # kept the last 2000
    assert stored.features["mouse_count"] == 2000


def test_invalid_page_ms_422(client):
    assert client.post(URL, json={"events": {}, "page_ms": -1}).status_code == 422


def test_custom_max_moves_respected():
    app = create_app(make_settings(max_moves=10))
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as c:
        body = {"events": {"moves": [{"x": 1, "y": 1, "t": i} for i in range(50)]}, "page_ms": 1}
        r = c.post(URL, json=body)
        assert r.status_code == 200
        with Session(app.state.engine) as s:
            stored = s.get(Assessment, uuid.UUID(r.json()["assessment_id"]))
    assert len(stored.raw_events["moves"]) == 10
    assert stored.features["mouse_count"] == 10


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_coordinates_rejected(client, bad):
    raw = '{"events": {"moves": [{"x": ' + bad + ', "y": 1, "t": 1}]}, "page_ms": 10}'
    r = client.post(URL, content=raw, headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_non_finite_scroll_rejected(client):
    raw = '{"events": {"scrolls": [{"y": NaN, "t": 1}]}, "page_ms": 10}'
    r = client.post(URL, content=raw, headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_collect_flag_tags_volunteer(client, session):
    r = client.post(URL, json=human_like_body() | {"collect": True})
    stored = session.get(Assessment, uuid.UUID(r.json()["assessment_id"]))
    assert stored.label_source == "volunteer"


def test_collect_flag_does_not_change_score(client):
    plain = client.post(URL, json=bot_like_body()).json()
    tagged = client.post(URL, json=bot_like_body() | {"collect": True}).json()
    assert tagged["score"] == plain["score"] and tagged["label"] == "bot"


def test_no_collect_flag_leaves_label_source_empty(client, session):
    r = client.post(URL, json=human_like_body())
    assert session.get(Assessment, uuid.UUID(r.json()["assessment_id"])).label_source is None


def test_rate_limit_returns_429():
    app = create_app(make_settings(assess_per_minute=3))
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as c:
        codes = [c.post(URL, json=bot_like_body()).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_rate_limit_is_per_ip():
    app = create_app(make_settings(assess_per_minute=1))
    Base.metadata.create_all(app.state.engine)
    with TestClient(app, client=("1.1.1.1", 1)) as a, TestClient(app, client=("2.2.2.2", 1)) as b:
        assert a.post(URL, json=bot_like_body()).status_code == 200
        assert b.post(URL, json=bot_like_body()).status_code == 200
        assert a.post(URL, json=bot_like_body()).status_code == 429
