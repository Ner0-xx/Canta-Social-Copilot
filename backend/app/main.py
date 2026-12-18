import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import verify_jwt
from app.config import get_settings
from app.routers import (
    analytics_api,
    content,
    engagement_api,
    health,
    oauth,
    research,
    schedule,
    sources,
    strategy,
)
from app.routers import settings as settings_router
from app.scheduler import scheduler
from app.services.research_agent import purge_all_expired_research
from app.services.scheduler_job import restore_pending_scheduled_jobs
from app.services.source_sync import sync_all_active_sources
from app.services.weekly_report import generate_weekly_report


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Register weekly report job (e.g. run every Monday at 00:00)
    scheduler.add_job(
        generate_weekly_report,
        "cron",
        day_of_week="mon",
        hour=0,
        minute=0,
        id="weekly_performance_report",
        replace_existing=True
    )
    scheduler.add_job(
        sync_all_active_sources,
        "interval",
        hours=24,
        id="daily_source_sync",
        next_run_time=datetime.now(UTC),
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    scheduler.add_job(
        purge_all_expired_research,
        "interval",
        hours=24,
        next_run_time=datetime.now(UTC),
        max_instances=1,
        coalesce=True,
        id="purge_expired_research",
        replace_existing=True,
    )

    restored_jobs = restore_pending_scheduled_jobs()
    if restored_jobs:
        import logging

        logging.getLogger(__name__).info(
            "Restored %s pending workspace-scoped publishing jobs.", restored_jobs
        )

    scheduler.start()
    yield
    scheduler.shutdown()

settings = get_settings()
frontend_origins = [
    origin.strip()
    for origin in settings.frontend_origin.split(",")
    if origin.strip()
]
app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
    expose_headers=["X-Image-Storage", "X-Image-Notice"],
)

os.makedirs("data/uploads", exist_ok=True)

app.include_router(health.router, prefix="/api")
app.include_router(oauth.router, prefix="/api")

# Protected Routes
app.include_router(content.router, prefix="/api", dependencies=[Depends(verify_jwt)])
app.include_router(sources.router, prefix="/api", dependencies=[Depends(verify_jwt)])
app.include_router(strategy.router, prefix="/api", dependencies=[Depends(verify_jwt)])
app.include_router(settings_router.router, prefix="/api", dependencies=[Depends(verify_jwt)])
app.include_router(schedule.router, prefix="/api", dependencies=[Depends(verify_jwt)])
app.include_router(analytics_api.router, prefix="/api", dependencies=[Depends(verify_jwt)])
app.include_router(engagement_api.router, prefix="/api", dependencies=[Depends(verify_jwt)])
app.include_router(research.router, prefix="/api", dependencies=[Depends(verify_jwt)])
