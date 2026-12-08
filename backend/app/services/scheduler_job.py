import logging
from datetime import UTC

from sqlalchemy import text

from app.db import SessionLocal
from app.scheduler import scheduler
from app.services.publisher import PublisherService

logger = logging.getLogger(__name__)


def process_scheduled_job(job_id: int, workspace_id: str | None = None) -> None:
    logger.info(f"APScheduler triggered for job {job_id}")
    if workspace_id is None:
        with SessionLocal() as bootstrap_session:
            bootstrap_session.info["is_worker"] = True
            workspace_id = bootstrap_session.connection().execute(
                text("SELECT workspace_id FROM scheduled_jobs WHERE id = :job_id"),
                {"job_id": job_id},
            ).scalar_one_or_none()
    if not workspace_id:
        logger.error("Scheduled job %s has no workspace; refusing to execute.", job_id)
        return

    with SessionLocal() as session:
        session.info["workspace_id"] = workspace_id
        try:
            PublisherService().execute_scheduled_job(job_id, session)
        except Exception:
            logger.exception("Error executing scheduled job %s", job_id)


def restore_pending_scheduled_jobs() -> int:
    with SessionLocal() as bootstrap_session:
        bootstrap_session.info["is_worker"] = True
        rows = bootstrap_session.connection().execute(
            text(
                "SELECT id, workspace_id, scheduled_at FROM scheduled_jobs "
                "WHERE status = 'pending'"
            )
        ).all()

    for job_id, workspace_id, scheduled_at in rows:
        run_at = scheduled_at
        if run_at.tzinfo is None:
            run_at = run_at.replace(tzinfo=UTC)
        scheduler.add_job(
            process_scheduled_job,
            "date",
            run_date=run_at,
            args=[job_id, workspace_id],
            id=f"job_{job_id}",
            replace_existing=True,
        )
    return len(rows)
