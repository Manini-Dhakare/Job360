"""Referral & Outreach Studio Router (/api/v1/agent)"""
from fastapi import APIRouter, Depends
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

router = APIRouter()


@router.get("/overview")
async def get_outreach_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Fetch candidate facts, tracker jobs, saved contacts, outreach logs, and real analytics."""
    data = await GrowthOutreachService.get_overview(db, current_user)
    return standard_success_response(data)


@router.post("/outreach/generate")
async def generate_outreach_variations(
    payload: OutreachGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Generate Professional, Friendly, and Concise AI outreach variations via Groq."""
    data = await GrowthOutreachService.generate_outreach(db, current_user, payload)
    return standard_success_response(data)


@router.post("/outreach/followup")
async def generate_followup_variations(
    payload: FollowupGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Generate 3-day, 5-day, or 7-day contextual follow-up variations (never auto-sent)."""
    data = await GrowthOutreachService.generate_followup(db, current_user, payload)
    return standard_success_response(data)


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
    return standard_success_response(data)


@router.delete("/outreach/{log_id}")
async def delete_outreach_log(
    log_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Delete an outreach log entry."""
    data = await GrowthOutreachService.delete_outreach_log(db, current_user, log_id)
    return standard_success_response(data)


@router.post("/contacts")
async def create_contact(
    payload: ContactCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Save a referrer contact (Employee / Alumni / Recruiter / Hiring Manager)."""
    data = await GrowthOutreachService.create_contact(db, current_user, payload)
    return standard_success_response(data)


@router.delete("/contacts/{contact_id}")
async def delete_contact(
    contact_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Delete a saved referrer contact."""
    data = await GrowthOutreachService.delete_contact(db, current_user, contact_id)
    return standard_success_response(data)
