from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from passive_captcha_ml.features import BASELINE_FEATURES
from passive_captcha_ml.model import ModelArtifact

from .body_limit import BodySizeLimitMiddleware
from .db import make_engine
from .routers import assess, health
from .settings import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Load once at startup so a missing or mismatched model fails the deploy, not a request.
        app.state.model = ModelArtifact.load(settings.model_path, BASELINE_FEATURES)
        yield
        app.state.engine.dispose()

    app = FastAPI(title="Passive CAPTCHA", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = make_engine(settings.database_url)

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
