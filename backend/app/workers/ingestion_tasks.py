"""Celery 3-Tier Job Ingestion Worker Tasks (Phase 3)"""
import asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.logging import logger
from app.modules.jobs.service import JobService


async def _run_sync(query: str) -> int:
    task_engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    task_session_maker = async_sessionmaker(
        bind=task_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )
    try:
        async with task_session_maker() as db:
            return await JobService.sync_external_sources(db, query=query)
    finally:
        await task_engine.dispose()


@celery_app.task(name="tasks.ingest_external_job_feeds", soft_time_limit=180, time_limit=240)
def ingest_external_job_feeds(query: str = "Software Engineer"):
    """Scheduled task to query India-focused external APIs and ATS feeds with deduplication."""
    inserted = asyncio.run(_run_sync(query))
    logger.info(f"India job ingestion finished for '{query}': {inserted} new jobs inserted.")
    return {"query": query, "inserted": inserted}
