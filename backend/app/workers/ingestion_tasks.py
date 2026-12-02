"""Celery 3-Tier Job Ingestion Worker Tasks (Phase 3)"""
import asyncio
from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.core.logging import logger
from app.modules.jobs.service import JobService


async def _run_sync(query: str) -> int:
    async with AsyncSessionLocal() as db:
        return await JobService.sync_external_sources(db, query=query)


@celery_app.task(name="tasks.ingest_external_job_feeds")
def ingest_external_job_feeds(query: str = "Software Engineer"):
    """Scheduled task to query India-focused external APIs and ATS feeds with deduplication."""
    inserted = asyncio.run(_run_sync(query))
    logger.info(f"India job ingestion finished for '{query}': {inserted} new jobs inserted.")
    return {"query": query, "inserted": inserted}
