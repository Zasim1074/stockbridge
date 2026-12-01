import logging
from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.api import routers
from app.db.session import engine

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

app = FastAPI(
    title="StockBridge API",
    version="1.0.0",
    openapi_url="/api/v1/openapi.json",
    docs_url="/api/docs",
)

@app.get("/health/live")
def liveness():
    return {"status": "ok", "service": "stockbridge-api"}


@app.get("/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            current_heads = set(MigrationContext.configure(connection).get_current_heads())
    except SQLAlchemyError as error:
        logging.getLogger(__name__).warning(
            "Readiness database check failed (%s)", type(error).__name__
        )
        raise HTTPException(status_code=503, detail="Database is unavailable") from error

    alembic_config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    expected_heads = set(ScriptDirectory.from_config(alembic_config).get_heads())
    if current_heads != expected_heads:
        logging.getLogger(__name__).warning(
            "Readiness migration check failed (current=%s expected=%s)",
            sorted(current_heads),
            sorted(expected_heads),
        )
        raise HTTPException(status_code=503, detail="Database migrations are not current")

    return {
        "status": "ok",
        "service": "stockbridge-api",
        "database": "connected",
        "migrations": "current",
    }

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip().rstrip("/").lower() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in routers:
    app.include_router(router)
