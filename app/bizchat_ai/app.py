from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from sqlalchemy.orm import Session

from bizchat_ai.api.routes import router
from bizchat_ai.core.config import get_settings
from bizchat_ai.core.logging import configure_logging
from bizchat_ai.core.rate_limit import RateLimitMiddleware, SimpleRateLimiter
from bizchat_ai.db.session import get_session_factory
from bizchat_ai.services.google_sheets import GoogleSheetsFAQSource
from bizchat_ai.services.kb_sync import KBSyncService
from bizchat_ai.services.mailer import SMTPMailer
from bizchat_ai.services.openai_client import OpenAIService
from bizchat_ai.services.retrieval import Retriever

logger = logging.getLogger(__name__)


def _run_sync_once(app: FastAPI) -> None:
    settings = app.state.settings
    if not settings.google_sheets_enabled or not settings.openai_enabled:
        logger.info("Skipping KB sync because integrations are not fully configured")
        return

    session_factory = get_session_factory(settings)
    db: Session = session_factory()
    try:
        service = KBSyncService(
            db=db,
            settings=settings,
            source=app.state.sheets_source,
            openai_service=app.state.openai_service,
        )
        service.sync()
        app.state.kb_last_sync_at = datetime.now(timezone.utc)
    except Exception:
        logger.exception("Knowledge base sync failed")
        db.rollback()
    finally:
        db.close()


async def _scheduler_loop(app: FastAPI) -> None:
    settings = app.state.settings
    while True:
        await asyncio.sleep(settings.kb_sync_interval_seconds)
        await asyncio.to_thread(_run_sync_once, app)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    app.state.settings = settings
    app.state.openai_service = OpenAIService(settings)
    app.state.sheets_source = GoogleSheetsFAQSource(settings)
    app.state.mailer = SMTPMailer(settings)
    app.state.retriever = Retriever()
    app.state.kb_last_sync_at = None
    app.state.scheduler_task = None

    if not settings.disable_startup_sync:
        await asyncio.to_thread(_run_sync_once, app)

    if not settings.disable_scheduler:
        app.state.scheduler_task = asyncio.create_task(_scheduler_loop(app))

    try:
        yield
    finally:
        scheduler_task = app.state.scheduler_task
        if scheduler_task is not None:
            scheduler_task.cancel()
            try:
                await scheduler_task
            except asyncio.CancelledError:
                pass


def create_app() -> FastAPI:
    app = FastAPI(
        title="BizChat AI",
        lifespan=lifespan,
    )
    settings = get_settings()
    app.add_middleware(
        RateLimitMiddleware,
        limiter=SimpleRateLimiter(limit_per_minute=settings.rate_limit_per_minute),
    )
    app.include_router(router)
    return app


app = create_app()
