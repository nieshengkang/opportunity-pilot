"""Application factory. Versioned API and database probes."""

import importlib
import importlib.util
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from pilot.adapters.database import health_engine
from pilot.api.catalog import router as catalog_router
from pilot.api.deliveries import router as deliveries_router
from pilot.api.opportunities import router
from pilot.api.quotes import router as quotes_router
from pilot.api.requirements import router as requirements_router
from pilot.api.responses import install_handlers
from pilot.api.reviews import router as reviews_router
from pilot.api.runs import router as runs_router
from pilot.config import Settings


def _web_router() -> APIRouter | None:
    """Mount the optional T10-FE web router without importing a missing package."""
    try:
        spec = importlib.util.find_spec("pilot.web.routes")
    except ModuleNotFoundError:
        return None
    if spec is None:
        return None
    module = importlib.import_module("pilot.web.routes")
    router = getattr(module, "router", None)
    if isinstance(router, APIRouter):
        return router
    return None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = health_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    app = FastAPI(title="商机智航", version="0.1.0.dev0", lifespan=lifespan)

    app.state.settings = settings
    app.state.engine = engine
    install_handlers(app)
    app.include_router(router)
    app.include_router(requirements_router)
    app.include_router(catalog_router)
    app.include_router(quotes_router)
    app.include_router(reviews_router)
    app.include_router(runs_router)
    app.include_router(deliveries_router)
    web = _web_router()
    if web is not None:
        app.include_router(web)

    @app.get("/health/live", tags=["health"])
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get(
        "/health/ready",
        tags=["health"],
        responses={503: {"description": "PostgreSQL 未配置或不可用"}},
    )
    def ready() -> dict[str, str]:
        if engine is not None:
            try:
                with engine.connect() as connection:
                    if connection.exec_driver_sql("SELECT 1").scalar_one() == 1:
                        return {"status": "ok"}
            except SQLAlchemyError:
                # Database exceptions may contain private connection details.
                pass
        raise HTTPException(status_code=503, detail="database_unavailable")

    return app


app = create_app()
