"""Job Exploration & Ingestion Router (Developer Squad 3)"""
from typing import Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.responses import standard_success_response
from app.core.database import get_db_session
from app.core.security import get_current_user
from app.modules.auth.models import User
from app.modules.jobs.aggregators import ensure_english_ui_job_fields, strip_html
from app.modules.jobs.models import Company, Job, JobSource
from app.modules.jobs.service import JobService
from app.modules.matching.service import MatchingService, compute_job_scores

router = APIRouter()


@router.get("/search")
async def search_jobs(
    query: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    remote: Optional[bool] = Query(default=None),
    source: Optional[str] = Query(default=None),
    min_score: float = Query(default=0.0, ge=0.0, le=100.0),
    sort_by: str = Query(default="best_match"),
    india_only: bool = Query(default=True),
    match_roles: bool = Query(default=True),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Paginated India-focused job search filtered by candidate's selected roles."""
    data = await JobService.search_jobs_paginated(
        db=db,
        user=current_user,
        query=query,
        location=location,
        remote=remote,
        source_filter=source,
        min_score=min_score,
        sort_by=sort_by,
        india_only=india_only,
        match_roles=match_roles,
        page=page,
        page_size=page_size,
        auto_sync_if_low=True,
    )
    return standard_success_response(data)


@router.post("/sync")
async def sync_jobs(
    query: Optional[str] = Query(default=None),
    source_filter: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Pull fresh India listings and remove portal-closed/expired jobs across user's roles."""
    target_roles = await JobService.get_user_target_roles(db, current_user)
    primary_query = (query or "").strip() or (target_roles[0] if target_roles else "Software Engineer")
    extra_queries = [] if (query and query.strip()) else target_roles[1:]
    stats = await JobService.sync_external_sources_detailed(
        db,
        query=primary_query,
        extra_queries=extra_queries,
        verify_limit=40,
        source_filter=source_filter,
    )
    return standard_success_response(stats)


@router.get("/{job_id}")
async def get_job_detail(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Retrieve full job description and ATS/Best Match breakdown."""
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid job ID.")
    res = await db.execute(
        select(Job, Company, JobSource)
        .outerjoin(Company, Job.company_id == Company.company_id)
        .outerjoin(JobSource, Job.source_id == JobSource.source_id)
        .where(
            Job.job_id == job_uuid,
            or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == current_user.user_id),
        )
    )
    row = res.first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    job, company, source = row
    if not await JobService.verify_single_job_live(db, job):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This job listing has expired or was removed on the source portal.",
        )
    raw_company = (company.name if company else None) or job.company_name or "Company"
    ui_title, ui_company, ui_location, ui_desc = ensure_english_ui_job_fields(
        job.title, raw_company, job.location, strip_html(job.description), job.source_url
    )
    profile, resume = await MatchingService.get_candidate_context(db, current_user)
    scores = compute_job_scores(
        ui_title, ui_desc, ui_location, bool(job.is_remote), job.min_yoe or 0, profile, resume
    )
    return standard_success_response(
        {
            "job_id": str(job.job_id),
            "title": ui_title,
            "company_name": ui_company,
            "source_name": (source.source_name if source else None) or job.source_platform or "Direct Portal",
            "source_url": job.source_url,
            "location": ui_location,
            "is_remote": bool(job.is_remote),
            "posted_at": job.posted_at.isoformat() if job.posted_at else None,
            "description": ui_desc,
            **scores,
        }
    )


@router.post("/{job_id}/save")
async def save_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Bookmark job listing to candidate profile."""
    data = await JobService.save_job(db, current_user, job_id)
    return standard_success_response(data)


@router.delete("/{job_id}/save")
async def unsave_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Remove bookmarked job listing."""
    data = await JobService.unsave_job(db, current_user, job_id)
    return standard_success_response(data)
