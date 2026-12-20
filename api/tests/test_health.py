import pytest
from conftest import make_settings
from fastapi.testclient import TestClient

from app.main import ConfigError, create_app
from passive_captcha_ml.model import ModelLoadError


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["model_version"].startswith("baseline")


def test_startup_fails_without_model(tmp_path):
    with pytest.raises(ModelLoadError):
        with TestClient(create_app(make_settings(model_path=tmp_path))):
            pass


def test_demo_page_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Passive CAPTCHA demo" in r.text
    assert "aadhaar" not in r.text.lower()


def test_demo_does_not_shadow_api(client):
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/demo.js").status_code == 200


PG_URL = "postgresql+psycopg://u:p@localhost/db"


@pytest.mark.parametrize("salt", ["dev-salt", "short"])
def test_non_sqlite_requires_real_salt(salt):
    with pytest.raises(ConfigError, match="IP_HASH_SALT"):
        create_app(make_settings(database_url=PG_URL, ip_hash_salt=salt))


def test_non_sqlite_accepts_long_salt():
    create_app(make_settings(database_url=PG_URL, ip_hash_salt="x" * 32))
