"""Celery 3-Tier Job Ingestion Worker Tasks (Phase 3)"""
from typing import Optional
import asyncio
from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.core.logging import logger
from app.modules.jobs.service import JobService


async def _run_sync(query: str, source_filter: Optional[str] = None) -> dict:
    async with AsyncSessionLocal() as db:
        return await JobService.sync_external_sources_detailed(
            db,
            query=query,
            verify_limit=200,
            source_filter=source_filter,
        )


@celery_app.task(name="tasks.ingest_external_job_feeds")
def ingest_external_job_feeds(query: str = "Software Engineer", source_filter: Optional[str] = None):
    """Scheduled task to query India external APIs/feeds, deduplicate, and prune removed jobs."""
    stats = asyncio.run(_run_sync(query, source_filter=source_filter))
    logger.info(
        f"India job ingestion finished for '{query}' (source={source_filter or 'all'}): "
        f"inserted={stats['inserted']}, removed={stats['removed']}, checked={stats['checked']}"
    )
    return {"query": query, "source_filter": source_filter, **stats}
