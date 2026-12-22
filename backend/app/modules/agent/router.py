"""Autonomous AI Job-Hunter Agent Router (Developer Squad 3)"""
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.responses import standard_success_response
from app.core.database import get_db_session
from app.core.security import get_current_user
from app.modules.agent.schemas import (
    ContactCreateRequest,
    FollowupGenerateRequest,
    OutreachCreateRequest,
    OutreachGenerateRequest,
    OutreachStatusUpdateRequest,
)
from app.modules.agent.service import GrowthOutreachService
from app.modules.auth.models import User
from app.modules.auth.notifications import send_best_match_email
from app.modules.jobs.service import JobService
from app.modules.profiles.models import Profile

router = APIRouter()


class AgentConfigPayload(BaseModel):
    target_titles: List[str] = ["Software Engineer"]
    locations: List[str] = ["Remote"]
    min_match_score: float = 70.0
    run_frequency: str = "DAILY"
    is_active: bool = True
    contact_phone: Optional[str] = None


class AgentRunPayload(BaseModel):
    notify_in_app: bool = True
    contact_phone: Optional[str] = None


@router.get("/config")
async def get_agent_config(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Retrieve candidate's Autonomous Job-Hunter Agent settings."""
    res = await db.execute(
        select(AgentConfiguration).where(AgentConfiguration.user_id == current_user.user_id)
    )
    cfg = res.scalar_one_or_none()
    prof_res = await db.execute(select(Profile).where(Profile.user_id == current_user.user_id))
    profile = prof_res.scalar_one_or_none()
    contact_phone = profile.phone if profile else None

    if not cfg:
        return standard_success_response(
            {
                "target_titles": ["Software Engineer"],
                "locations": ["Remote"],
                "min_match_score": 70.0,
                "run_frequency": "DAILY",
                "is_active": True,
                "last_run_at": None,
                "contact_phone": contact_phone,
            }
        )
    return standard_success_response(
        {
            "target_titles": cfg.target_titles or [],
            "locations": cfg.locations or [],
            "min_match_score": float(cfg.min_match_score),
            "run_frequency": cfg.run_frequency,
            "is_active": bool(cfg.is_active),
            "last_run_at": cfg.last_run_at.isoformat() if cfg.last_run_at else None,
            "contact_phone": contact_phone,
        }
    )


@router.post("/outreach/generate")
async def generate_outreach_variations(
    payload: OutreachGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Save Autonomous Job-Hunter Agent settings."""
    res = await db.execute(
        select(AgentConfiguration).where(AgentConfiguration.user_id == current_user.user_id)
    )
    cfg = res.scalar_one_or_none()
    freq = payload.run_frequency.upper()
    if freq not in ("DAILY", "WEEKLY"):
        freq = "DAILY"

    if not cfg:
        cfg = AgentConfiguration(
            user_id=current_user.user_id,
            target_titles=payload.target_titles,
            locations=payload.locations,
            min_match_score=payload.min_match_score,
            run_frequency=freq,
            is_active=payload.is_active,
        )
        db.add(cfg)
    else:
        cfg.target_titles = payload.target_titles
        cfg.locations = payload.locations
        cfg.min_match_score = payload.min_match_score
        cfg.run_frequency = freq
        cfg.is_active = payload.is_active

    if payload.contact_phone is not None:
        cleaned_phone = payload.contact_phone.strip() or None
        prof_res = await db.execute(select(Profile).where(Profile.user_id == current_user.user_id))
        profile = prof_res.scalar_one_or_none()
        if profile:
            profile.phone = cleaned_phone
        elif cleaned_phone:
            db.add(Profile(user_id=current_user.user_id, phone=cleaned_phone))

    await db.commit()
    return standard_success_response({"updated": True})


@router.post("/run-now")
async def run_agent_now(
    payload: Optional[AgentRunPayload] = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Run an immediate Job-Hunter scan and send SMS alert if a perfect match is found."""
    res = await db.execute(
        select(AgentConfiguration).where(AgentConfiguration.user_id == current_user.user_id)
    )
    cfg = res.scalar_one_or_none()
    min_score = float(cfg.min_match_score) if cfg else 65.0
    query = cfg.target_titles[0] if cfg and cfg.target_titles else None


@router.post("/outreach")
async def create_outreach_log(
    payload: OutreachCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Save an outreach draft or sent message to the Outreach Tracker."""
    data = await GrowthOutreachService.create_outreach_log(db, current_user, payload)
    return standard_success_response(data)


@router.patch("/outreach/{log_id}")
async def update_outreach_status(
    log_id: str,
    payload: OutreachStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Update outreach log status (Draft / Sent / Replied / Follow-up / Referred / Rejected)."""
    data = await GrowthOutreachService.update_outreach_status(
        db, current_user, log_id, payload.status
    )

    match_notification = None
    should_notify = payload.notify_in_app if payload is not None else True
    if jobs and should_notify:
        prof_res = await db.execute(select(Profile).where(Profile.user_id == current_user.user_id))
        profile = prof_res.scalar_one_or_none()
        phone = (
            (payload.contact_phone.strip() if payload and payload.contact_phone else None)
            or (profile.phone if profile else None)
        )
        top_job = jobs[0]
        candidate_name = (
            (profile.full_name if profile and profile.full_name else None)
            or current_user.email.split("@")[0]
        )
        job_title = top_job.get("title", "Matching Role")
        company_name = top_job.get("company_name", "Hiring Company")
        match_score = float(top_job.get("best_match_score") or min_score)
        email_sent = await send_best_match_email(
            to_email=current_user.email,
            candidate_name=candidate_name,
            job_title=job_title,
            company_name=company_name,
            match_score=match_score,
            source_url=top_job.get("source_url"),
        )
        email_note = f" Email sent to {current_user.email}." if email_sent else ""
        match_notification = {
            "title": "We are finding the best match for you!",
            "message": f"{candidate_name}, we found a {match_score:.0f}% match: {job_title} at {company_name}.{email_note}",
            "contact_phone": phone,
            "job_title": job_title,
            "company_name": company_name,
            "match_score": match_score,
            "source_url": top_job.get("source_url"),
            "email_sent": email_sent,
        }

    return standard_success_response(
        {
            "discoveries": jobs[:10],
            "count": len(jobs),
            "match_notification": match_notification,
        }
    )
