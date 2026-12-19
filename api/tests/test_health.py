import pytest
from fastapi.testclient import TestClient
from passive_captcha_ml.model import ModelLoadError

from app.main import create_app
from conftest import make_settings


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["model_version"].startswith("baseline")


def test_startup_fails_without_model(tmp_path):
    with pytest.raises(ModelLoadError):
        with TestClient(create_app(make_settings(model_path=tmp_path))):
            pass
