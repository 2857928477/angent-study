from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlmodel import Session

from backend.app.api.auth import router as auth_router
from backend.app.api.conversations import router as conversations_router
from backend.app.api.documents import router as documents_router
from backend.app.api.preferences import router as preferences_router
from backend.app.api.qa import router as qa_router
from backend.app.api.search import router as search_router
from backend.app.api.summary import router as summary_router
from backend.app.api.workspaces import router as workspaces_router
from backend.app.core.config import Settings
from backend.app.db.database import build_engine
from backend.app.db.migrations import upgrade_database
from backend.app.services.bootstrap import bootstrap_initial_data
from backend.app.services.runtime import build_runtime_services


def build_app(settings: Settings | None = None, engine=None) -> FastAPI:
    settings = settings or Settings()
    engine = engine or build_engine(settings)
    upgrade_database(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            yield
        finally:
            app.state.services.close()

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.services = build_runtime_services(settings)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)

    app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
    app.include_router(workspaces_router, prefix="/api", tags=["workspaces"])
    app.include_router(conversations_router, prefix="/api", tags=["conversations"])
    app.include_router(documents_router, prefix="/api", tags=["documents"])
    app.include_router(qa_router, prefix="/api", tags=["qa"])
    app.include_router(preferences_router, prefix="/api", tags=["preferences"])
    app.include_router(search_router, prefix="/api", tags=["search"])
    app.include_router(summary_router, prefix="/api", tags=["summary"])
    return app
