from contextlib import asynccontextmanager

from fastapi import FastAPI

from .db import Base, engine
from .routers import advisor, catches, conditions


@asynccontextmanager
async def lifespan(app: FastAPI):
    # SQLite for v1 — create tables on startup; move to Alembic migrations if/when
    # the schema outgrows this.
    Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="AI Fishing Advisor API",
        version="0.1.0",
        description="Backend for the AI Fishing Advisor mobile app. "
        "All AI/LLM calls happen server-side; clients authenticate with an "
        "anonymous device ID via the X-Device-ID header.",
        lifespan=lifespan,
    )
    app.include_router(conditions.router)
    app.include_router(advisor.router)
    app.include_router(catches.router)

    @app.get("/health", tags=["meta"])
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
