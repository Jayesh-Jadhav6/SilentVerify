from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import Base
from app.main import create_app
from app.settings import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = REPO_ROOT / "models" / "baseline"
DEMO_DIR = REPO_ROOT / "demo"


def make_settings(**overrides) -> Settings:
    values = {"database_url": "sqlite://", "model_path": MODEL_DIR, "ip_hash_salt": "test-salt",
              "demo_dir": DEMO_DIR}
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def app():
    app = create_app(make_settings())
    Base.metadata.create_all(app.state.engine)
    return app


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def session(app, client):
    with Session(app.state.engine) as s:
        yield s
