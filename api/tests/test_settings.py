import pytest

from app.settings import Settings


@pytest.mark.parametrize("raw", ["postgres://u:p@h/db", "postgresql://u:p@h/db"])
def test_postgres_scheme_normalized(raw):
    assert Settings(database_url=raw).database_url == "postgresql+psycopg://u:p@h/db"


def test_sqlite_url_untouched():
    assert Settings(database_url="sqlite:///./dev.db").database_url == "sqlite:///./dev.db"
