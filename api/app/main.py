from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from passive_captcha_ml.features import BASELINE_FEATURES
from passive_captcha_ml.model import ModelArtifact

from .body_limit import BodySizeLimitMiddleware
from .db import make_engine
from .rate_limit import RateLimiter
from .routers import assess, health
from .settings import Settings, get_settings

MIN_SALT_LENGTH = 16


class ConfigError(RuntimeError):
    """The service is misconfigured and must not start."""


def _check_config(settings: Settings) -> None:
    # A known or short salt makes IP hashes reversible (IPv4 is small), so a real
    # database must not run with the development default.
    if settings.database_url.startswith("sqlite"):
        return
    if settings.ip_hash_salt == "dev-salt" or len(settings.ip_hash_salt) < MIN_SALT_LENGTH:
        raise ConfigError(
            f"IP_HASH_SALT must be set to a secret of at least {MIN_SALT_LENGTH} characters "
            "when using a non-SQLite database"
        )


async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Leave out the rejected input: it may not be JSON-serializable (NaN) and needn't be echoed.
    errors = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    _check_config(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Load once at startup so a missing or mismatched model fails the deploy, not a request.
        app.state.model = ModelArtifact.load(settings.model_path, BASELINE_FEATURES)
        yield
        app.state.engine.dispose()

    app = FastAPI(title="Passive CAPTCHA", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.state.engine = make_engine(settings.database_url)
    app.state.assess_limiter = RateLimiter(settings.assess_per_minute)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["POST", "GET"],
            allow_headers=["content-type"],
        )

    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_body_bytes)

    app.include_router(health.router)
    app.include_router(assess.router)
    # Mounted last so API routes always win over static files.
    if settings.demo_dir and settings.demo_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.demo_dir, html=True), name="demo")
    return app
