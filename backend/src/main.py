from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .agent.studio import Studio
from .config import config
from .db.database import Database
from .db.seed import seed_api_keys, seed_skills
from .origins import LOCAL
from .routers.design_systems import router as design_systems_router
from .routers.models import router as models_router
from .routers.projects import router as projects_router
from .routers.runs import router as runs_router
from .routers.settings import router as settings_router
from .routers.skills import router as skills_router

structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, config.log_level.upper(), logging.INFO)),
    logger_factory=structlog.PrintLoggerFactory(),
)

logger: structlog.BoundLogger = structlog.get_logger()

_db = Database(config.db_path)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    await _db.initialize()
    await seed_skills(_db.conn)
    await seed_api_keys(_db.conn)
    app.state.db = _db
    app.state.studio = Studio(_db.conn, _db.folder)
    await app.state.studio.runs.recover()
    logger.info("app.started", host=config.host, port=config.port)
    yield
    await app.state.studio.close()
    await _db.close()
    logger.info("app.stopped")


app = FastAPI(title="OpenStitch API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=LOCAL,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects_router)
app.include_router(runs_router)
app.include_router(models_router, prefix="/api")
app.include_router(settings_router, prefix="/api")
app.include_router(design_systems_router)
app.include_router(skills_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
