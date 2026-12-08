"""Skill Assessments & Verified Badges Router (Developer Squad 4)"""
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.responses import standard_success_response
from app.core.database import get_db_session
from app.core.security import get_current_user
from app.modules.assessments.schemas import QuizGenerateRequest, QuizSubmitRequest
from app.modules.assessments.service import AssessmentService
from app.modules.auth.models import User

router = APIRouter()


@router.get("/quizzes")
async def list_quizzes(current_user: User = Depends(get_current_user)):
    """Return available scenario-based skill assessment quizzes."""
    return standard_success_response(AssessmentService.list_quizzes())


@router.get("/recommendations")
async def get_recommended_assessments(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Return personalized IT or Non-IT quiz recommendations from resume & target role."""
    data = await AssessmentService.get_recommendations(db, current_user)
    return standard_success_response(data)


@router.post("/generate")
async def generate_quiz(
    payload: QuizGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Generate a fresh AI quiz (for a track, custom skill, or JD) backed by a server session."""
    data = await AssessmentService.generate_quiz(
        db=db,
        user=current_user,
        quiz_id=payload.quiz_id,
        custom_skill=payload.custom_skill,
        job_description=payload.job_description,
        difficulty=payload.difficulty,
        timer_minutes=payload.timer_minutes,
        prefer_fresh_ai=payload.prefer_fresh_ai,
    )
    return standard_success_response(data)


@router.get("/history")
async def get_assessment_history(
    limit: Optional[int] = Query(default=None, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Return persisted Verified Skill Badges and past quiz attempts."""
    data = await AssessmentService.get_history(db, current_user, limit=limit, offset=offset)
    return standard_success_response(data)


@router.get("/attempts/{attempt_id}")
async def get_attempt_detail(
    attempt_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Return full question-by-question review, topic breakdown, and explanations for a saved attempt."""
    data = await AssessmentService.get_attempt_detail(db, current_user, attempt_id)
    return standard_success_response(data)


@router.delete("/attempts/{attempt_id}")
async def delete_attempt(
    attempt_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Delete an assessment attempt owned by the user and recalculate badges & history."""
    data = await AssessmentService.delete_attempt(db, current_user, attempt_id)
    return standard_success_response(data)


@router.post("/submit")
async def submit_quiz(
    payload: QuizSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Grade quiz submission, persist score & Verified Skill Badge, and return topic breakdown."""
    data = await AssessmentService.submit_quiz(
        db=db,
        user=current_user,
        quiz_id=payload.quiz_id,
        answers=payload.answers,
        session_id=payload.session_id,
        difficulty=payload.difficulty,
        timer_minutes=payload.timer_minutes,
        time_spent_seconds=payload.time_spent_seconds,
    )
    return standard_success_response(data)
