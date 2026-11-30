"""Application entry point.

    uvicorn server.main:app --reload     # development, auto-reload
    python -m server.main                # run with HOST / PORT from the environment
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from server.analysis.factory import build_pipeline
from server.analysis.worker import AnalysisWorker
from server.api.errors import register_error_handlers
from server.core.config import settings
from server.core.log_setup import configure_logging
from server.db.init_db import init_db
from server.db.session import SessionLocal
from server.routers import api_router
from server.services import suggestion as suggestion_service

log = logging.getLogger("commcoach.analysis")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    init_db()

    # Recordings are analysed on background threads, so receiving audio is never held up.
    pipeline = build_pipeline()
    worker = AnalysisWorker(pipeline.run, settings.analysis_workers) if pipeline else None
    app.state.analysis_worker = worker

    # Pick up recordings an earlier run of the server did not finish (or could not start).
    with SessionLocal() as db:
        unfinished = suggestion_service.recover_unfinished(db)
    if worker:
        for session_id in unfinished:
            worker.submit(session_id)
        if unfinished:
            log.info("Requeued %d recording(s) for analysis", len(unfinished))
    elif unfinished:
        log.warning("%d recording(s) are waiting for analysis", len(unfinished))

    try:
        yield
    finally:
        if worker:
            worker.stop()


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()


def run() -> None:
    import uvicorn

    uvicorn.run("server.main:app", host=settings.host, port=settings.port)


if __name__ == "__main__":
    run()
