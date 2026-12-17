"""Profiles Domain Router (Module 2)"""
from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.responses import standard_success_response
from app.core.database import get_db_session
from app.core.security import get_current_user
from app.modules.auth.models import User
from app.modules.profiles.schemas import (
    EducationPayload,
    ExperiencePayload,
    ProfileSkillAddRequest,
    ProfileUpdateRequest,
)
from app.modules.profiles.service import ProfileService

router = APIRouter()


@router.get("/me")
async def get_current_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Fetch canonical profile, job preferences, education, experience, and skills."""
    data = await ProfileService.get_full_profile(db, current_user)
    return standard_success_response(data)


@router.put("/me")
async def update_current_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Update personal info, job preferences, skills, or equal employment attributes."""
    data = await ProfileService.update_profile(db, current_user, payload)
    from app.modules.lwd.service import notify_lwd_candidate_updated

    await notify_lwd_candidate_updated(db, str(current_user.user_id))
    return standard_success_response(data)


@router.post("/education")
async def add_education(
    payload: EducationPayload,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    data = await ProfileService.add_education(db, current_user, payload)
    return standard_success_response(data)


@router.put("/education/{edu_id}")
async def update_education(
    edu_id: str,
    payload: EducationPayload,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    data = await ProfileService.update_education(db, current_user, edu_id, payload)
    return standard_success_response(data)


@router.delete("/education/{edu_id}")
async def delete_education(
    edu_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    data = await ProfileService.delete_education(db, current_user, edu_id)
    return standard_success_response(data)


@router.post("/experience")
async def add_experience(
    payload: ExperiencePayload,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    data = await ProfileService.add_experience(db, current_user, payload)
    return standard_success_response(data)


@router.put("/experience/{exp_id}")
async def update_experience(
    exp_id: str,
    payload: ExperiencePayload,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    data = await ProfileService.update_experience(db, current_user, exp_id, payload)
    return standard_success_response(data)


@router.delete("/experience/{exp_id}")
async def delete_experience(
    exp_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    data = await ProfileService.delete_experience(db, current_user, exp_id)
    return standard_success_response(data)


@router.post("/skills")
async def add_candidate_skills(
    payload: ProfileSkillAddRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Add skills to candidate profile."""
    data = await ProfileService.add_skills(db, current_user, payload.skill_names)
    return standard_success_response(data)


@router.post("/autofill-resume")
async def autofill_profile_from_resume(
    file: UploadFile = File(...),
    replace: bool = Query(False, description="If true, replace existing profile, education, experience, and skills from scratch."),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Parse an uploaded resume (PDF/DOCX) and autofill the candidate's profile."""
    data = await ProfileService.autofill_from_resume(db, current_user, file, replace=replace)
    return standard_success_response(data)
