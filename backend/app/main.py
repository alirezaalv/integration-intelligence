"""FastAPI entry point."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import router
from app.core.config import get_settings
from app.db import init_db
from app.services.runs import cancel_active_runs, mark_orphans_failed

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    n = mark_orphans_failed()
    if n:
        logging.getLogger("integration_intelligence").warning("Marked %d interrupted run(s) as failed", n)
    yield
    await cancel_active_runs()


app = FastAPI(title="Integration Intelligence API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
