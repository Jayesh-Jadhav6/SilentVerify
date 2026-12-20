from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", protected_namespaces=())

    database_url: str = "sqlite:///./dev.db"
    ip_hash_salt: str = "dev-salt"
    model_path: Path = Path("models/baseline")
    demo_dir: Path | None = Path("demo")
    cors_origins: list[str] = []
    max_body_bytes: int = 262_144
    max_moves: int = 2000
    assess_per_minute: int = 30

    @field_validator("database_url")
    @classmethod
    def _normalize_postgres_scheme(cls, url: str) -> str:
        # Render and Neon hand out postgres:// URLs; SQLAlchemy needs the psycopg 3 driver named.
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
