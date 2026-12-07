"""Resume Builder, Upload & Parsing Router"""
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.responses import standard_success_response
from app.core.database import get_db_session
from app.core.security import get_current_user
from app.modules.auth.models import User
from app.modules.profiles.models import Profile
from app.modules.resumes.builder_service import ResumeBuilderService
from app.modules.resumes.models import Resume
from app.modules.resumes.schemas import ResumeBuilderGenerateRequest, ResumeBuilderUpdateRequest
from app.modules.resumes.service import ResumeService

router = APIRouter()


@router.get("/builder/templates")
async def list_builder_templates():
    """Return all available ATS-friendly AI Resume Builder templates."""
    return standard_success_response(ResumeBuilderService.list_templates())


@router.post("/builder/generate", status_code=status.HTTP_201_CREATED)
async def generate_builder_resume(
    payload: ResumeBuilderGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Generate a polished AI resume from structured form inputs and persist it to DB."""
    data = await ResumeBuilderService.generate_and_save(db, current_user, payload)
    return standard_success_response(data)


@router.get("/builder/{build_id}")
async def get_builder_resume(
    build_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Retrieve a generated resume build by ID."""
    data = await ResumeBuilderService.get_build(db, current_user, build_id)
    return standard_success_response(data)


@router.put("/builder/{build_id}")
async def update_builder_resume(
    build_id: str,
    payload: ResumeBuilderUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Save user edits or template changes to a generated resume build."""
    data = await ResumeBuilderService.update_build(db, current_user, build_id, payload)
    return standard_success_response(data)


@router.get("/builder/{build_id}/pdf")
async def download_builder_resume_pdf(
    build_id: str,
    template: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Stream a print-ready A4 PDF for the generated resume build."""
    pdf_bytes, filename = await ResumeBuilderService.export_pdf(
        db, current_user, build_id, template_override=template
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Upload PDF/DOCX resume, extract skills, and compute ATS baseline."""
    data = await ResumeService.upload_and_parse(db, current_user, file)
    return standard_success_response(data)


@router.get("")
async def list_resumes(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """List all uploaded resumes for the authenticated candidate."""
    data = await ResumeService.list_resumes(db, current_user)
    return standard_success_response(data)


@router.get("/{resume_id}/parsed")
async def get_parsed_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Retrieve structured JSON entities from parsed resume."""
    prof_res = await db.execute(select(Profile).where(Profile.user_id == current_user.user_id))
    profile = prof_res.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    res = await db.execute(
        select(Resume).where(Resume.resume_id == resume_id, Resume.profile_id == profile.profile_id)
    )
    resume = res.scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    return standard_success_response(
        {
            "resume_id": str(resume.resume_id),
            "title": resume.title,
            "is_primary": resume.is_primary,
            "parsed_json": resume.parsed_json or {},
            "created_at": resume.created_at.isoformat(),
        }
    )


@router.post("/{resume_id}/primary")
async def set_primary_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Set the active primary resume used for ATS & Best Match scoring."""
    data = await ResumeService.set_primary(db, current_user, resume_id)
    return standard_success_response(data)


@router.delete("/{resume_id}")
async def delete_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Delete an uploaded resume."""
    data = await ResumeService.delete_resume(db, current_user, resume_id)
    return standard_success_response(data)
