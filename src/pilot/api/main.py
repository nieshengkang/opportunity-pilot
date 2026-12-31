"""Application factory. Versioned API and database probes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from pilot.adapters.database import health_engine
from pilot.api.opportunities import router
from pilot.api.responses import install_handlers
from pilot.config import Settings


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
