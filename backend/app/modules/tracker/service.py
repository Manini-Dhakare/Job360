"""Kanban Job Application Tracker Service (Module 12)"""
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional
from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.jobs.models import Company, Job, JobSource
from app.modules.tracker.models import Application

VALID_STATUSES = (
    "WISHLIST",
    "VIEWED",
    "APPLIED",
    "PHONE_SCREEN",
    "TECH_INTERVIEW",
    "FINAL_ROUND",
    "OFFERED",
    "REJECTED",
    "ARCHIVE",
)


def _normalize_status(raw_status: str) -> str:
    norm = raw_status.strip().upper()
    if norm == "WISHLISTED":
        return "WISHLIST"
    if norm == "INTERVIEWING":
        return "TECH_INTERVIEW"
    if norm in ("OFFER_RECEIVED", "OFFER RECEIVED"):
        return "OFFERED"
    if norm == "ARCHIVED":
        return "ARCHIVE"
    return norm


class TrackerService:
    """Service layer for application lifecycle tracking."""

    @staticmethod
    async def get_kanban(db: AsyncSession, user: User) -> Dict[str, List[dict]]:
        stmt = (
            select(Application, Job, Company, JobSource)
            .join(Job, Application.job_id == Job.job_id)
            .outerjoin(Company, Job.company_id == Company.company_id)
            .outerjoin(JobSource, Job.source_id == JobSource.source_id)
            .where(
                Application.user_id == user.user_id,
                or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user.user_id),
            )
            .order_by(Application.applied_at.desc())
        )
        res = await db.execute(stmt)
        rows = res.all()

        columns: Dict[str, List[dict]] = {
            "WISHLIST": [],
            "VIEWED": [],
            "APPLIED": [],
            "INTERVIEWING": [],
            "OFFERED": [],
            "REJECTED": [],
            "ARCHIVE": [],
        }

        for app, job, company, source in rows:
            card = {
                "app_id": str(app.app_id),
                "job_id": str(app.job_id),
                "title": job.title,
                "company_name": (company.name if company else None) or job.company_name or "Company",
                "source_name": (source.source_name if source else None) or job.source_platform or "Portal",
                "source_url": job.source_url,
                "location": job.location,
                "status": app.status,
                "notes": app.notes,
                "interview_date": app.interview_date.isoformat() if app.interview_date else None,
                "applied_at": app.applied_at.isoformat(),
            }
            if app.status in ("PHONE_SCREEN", "TECH_INTERVIEW", "FINAL_ROUND"):
                columns["INTERVIEWING"].append(card)
            elif app.status in columns:
                columns[app.status].append(card)
            else:
                columns["WISHLIST"].append(card)

        return columns

    @staticmethod
    async def create_application(
        db: AsyncSession,
        user: User,
        job_id: str,
        app_status: str = "WISHLIST",
        notes: Optional[str] = None,
    ) -> dict:
        try:
            job_uuid = uuid.UUID(str(job_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid job ID.") from exc

        job_visible = (
            await db.execute(
                select(Job).where(
                    Job.job_id == job_uuid,
                    or_(Job.created_by_user_id.is_(None), Job.created_by_user_id == user.user_id),
                )
            )
        ).scalar_one_or_none()
        if not job_visible:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

        norm_status = _normalize_status(app_status)
        if norm_status not in VALID_STATUSES:
            norm_status = "WISHLIST"

        existing_res = await db.execute(
            select(Application).where(Application.user_id == user.user_id, Application.job_id == job_uuid)
        )
        existing = existing_res.scalars().first()
        if existing:
            existing.status = norm_status
            if notes:
                existing.notes = notes
            await db.commit()
            await db.refresh(existing)
            return {"app_id": str(existing.app_id), "status": existing.status}

        try:
            async with db.begin_nested():
                app = Application(
                    user_id=user.user_id,
                    job_id=job_uuid,
                    status=norm_status,
                    notes=notes,
                )
                db.add(app)
            await db.commit()
            await db.refresh(app)
            return {"app_id": str(app.app_id), "status": app.status}
        except IntegrityError:
            await db.rollback()
            existing = (
                await db.execute(
                    select(Application).where(Application.user_id == user.user_id, Application.job_id == job_uuid)
                )
            ).scalars().first()
            if existing:
                return {"app_id": str(existing.app_id), "status": existing.status}
            raise

    @staticmethod
    async def update_status(
        db: AsyncSession,
        user: User,
        app_id: str,
        new_status: Optional[str] = None,
        notes: Optional[str] = None,
        interview_date: Optional[str] = None,
    ) -> dict:
        try:
            app_uuid = uuid.UUID(str(app_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid application ID.") from exc

        res = await db.execute(
            select(Application).where(Application.app_id == app_uuid, Application.user_id == user.user_id)
        )
        app = res.scalar_one_or_none()
        if not app:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

        if new_status:
            norm = _normalize_status(new_status)
            if norm not in VALID_STATUSES:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid status.")
            app.status = norm

        if notes is not None:
            app.notes = notes

        if interview_date is not None:
            raw_dt = interview_date.strip()
            if not raw_dt:
                app.interview_date = None
            else:
                if raw_dt.endswith("Z"):
                    raw_dt = raw_dt[:-1] + "+00:00"
                try:
                    parsed_dt = datetime.fromisoformat(raw_dt)
                except ValueError as exc:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Invalid interview_date ISO format.",
                    ) from exc
                if parsed_dt.tzinfo is not None:
                    parsed_dt = parsed_dt.astimezone(timezone.utc).replace(tzinfo=None)
                app.interview_date = parsed_dt

        await db.commit()
        await db.refresh(app)
        return {
            "app_id": str(app.app_id),
            "status": app.status,
            "notes": app.notes,
            "interview_date": app.interview_date.isoformat() if app.interview_date else None,
        }

    @staticmethod
    async def delete_application(db: AsyncSession, user: User, app_id: str) -> dict:
        try:
            app_uuid = uuid.UUID(str(app_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid application ID.") from exc

        res = await db.execute(
            select(Application).where(Application.app_id == app_uuid, Application.user_id == user.user_id)
        )
        app = res.scalar_one_or_none()
        if not app:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
        await db.delete(app)
        await db.commit()
        return {"deleted": True, "app_id": str(app_uuid)}
