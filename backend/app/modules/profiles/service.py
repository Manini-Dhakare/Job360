"""Profile Domain Service Layer"""
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.profiles.models import Education, Experience, Profile
from app.modules.profiles.schemas import (
    EducationPayload,
    ExperiencePayload,
    ProfileUpdateRequest,
)


def _parse_optional_date(raw: Optional[str]) -> Optional[datetime]:
    if not raw or not raw.strip():
        return None
    val = raw.strip()
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y"):
        try:
            return datetime.strptime(val, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def _format_date(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    return dt.strftime("%Y-%m")


class ProfileService:
    """Business logic for candidate profiles, job preferences, education, experience, and skills."""

    @staticmethod
    async def get_or_create_profile(db: AsyncSession, user: User) -> Profile:
        res = await db.execute(select(Profile).where(Profile.user_id == user.user_id))
        profile = res.scalar_one_or_none()
        if not profile:
            profile = Profile(
                user_id=user.user_id,
                target_role="Software Engineer",
                yoe=2.0,
                location="India",
                remote_pref="REMOTE",
                skills=[],
                equal_employment={},
            )
            db.add(profile)
            await db.commit()
            await db.refresh(profile)
        return profile

    @staticmethod
    async def get_full_profile(db: AsyncSession, user: User) -> Dict[str, Any]:
        profile = await ProfileService.get_or_create_profile(db, user)

        edu_res = await db.execute(
            select(Education)
            .where(Education.profile_id == profile.profile_id)
            .order_by(Education.end_date.desc())
        )
        education_rows = edu_res.scalars().all()

        exp_res = await db.execute(
            select(Experience)
            .where(Experience.profile_id == profile.profile_id)
            .order_by(Experience.is_current.desc(), Experience.start_date.desc())
        )
        experience_rows = exp_res.scalars().all()

        skills_list = list(profile.skills or [])
        eeo = dict(profile.equal_employment or {})

        checks = [
            bool((profile.full_name or "").strip()),
            bool((profile.phone or "").strip()),
            bool((profile.linkedin_url or "").strip()),
            bool((profile.target_role or "").strip()),
            bool((profile.location or "").strip()),
            len(education_rows) > 0,
            len(experience_rows) > 0,
            len(skills_list) > 0,
        ]
        completeness = int(round((sum(1 for c in checks if c) / len(checks)) * 100))

        return {
            "profile_id": str(profile.profile_id),
            "email": user.email,
            "full_name": profile.full_name or "",
            "phone": profile.phone or "",
            "linkedin_url": profile.linkedin_url or "",
            "headline": profile.headline or "",
            "bio": profile.bio or "",
            "target_role": profile.target_role or "",
            "yoe": float(profile.yoe) if profile.yoe is not None else 0.0,
            "location": profile.location or "",
            "remote_pref": profile.remote_pref or "REMOTE",
            "skills": skills_list,
            "equal_employment": eeo,
            "privacy_policy_accepted": bool(profile.privacy_policy_accepted),
            "employer_discoverable": bool(profile.employer_discoverable),
            "completeness": completeness,
            "education": [
                {
                    "edu_id": str(e.edu_id),
                    "institution": e.institution,
                    "degree": e.degree or "",
                    "field_of_study": e.field_of_study or "",
                    "start_date": _format_date(e.start_date),
                    "end_date": _format_date(e.end_date),
                    "gpa": float(e.gpa) if e.gpa is not None else None,
                }
                for e in education_rows
            ],
            "experience": [
                {
                    "exp_id": str(ex.exp_id),
                    "company": ex.company,
                    "title": ex.title,
                    "location": ex.location or "",
                    "start_date": _format_date(ex.start_date),
                    "end_date": _format_date(ex.end_date),
                    "is_current": bool(ex.is_current),
                    "bullets": list(ex.bullets or []),
                }
                for ex in experience_rows
            ],
        }

    @staticmethod
    async def update_profile(
        db: AsyncSession, user: User, payload: ProfileUpdateRequest
    ) -> Dict[str, Any]:
        profile = await ProfileService.get_or_create_profile(db, user)
        data = payload.model_dump(exclude_unset=True)

        for field in (
            "full_name",
            "phone",
            "linkedin_url",
            "headline",
            "bio",
            "target_role",
            "location",
        ):
            if field in data and data[field] is not None:
                setattr(profile, field, data[field].strip())

        if "yoe" in data and data["yoe"] is not None:
            profile.yoe = data["yoe"]

        if "remote_pref" in data and data["remote_pref"]:
            pref = data["remote_pref"].strip().upper()
            if pref in ("REMOTE", "HYBRID", "ONSITE"):
                profile.remote_pref = pref

        if "skills" in data and data["skills"] is not None:
            cleaned: List[str] = []
            seen = set()
            for s in data["skills"]:
                val = (s or "").strip()
                if val and val.lower() not in seen:
                    seen.add(val.lower())
                    cleaned.append(val)
            profile.skills = cleaned

        if "equal_employment" in data and data["equal_employment"] is not None:
            profile.equal_employment = data["equal_employment"]

        if "employer_discoverable" in data and data["employer_discoverable"] is not None:
            profile.employer_discoverable = bool(data["employer_discoverable"])

        profile.updated_at = datetime.utcnow()
        await db.commit()
        return await ProfileService.get_full_profile(db, user)

    @staticmethod
    async def add_education(
        db: AsyncSession, user: User, payload: EducationPayload
    ) -> Dict[str, Any]:
        profile = await ProfileService.get_or_create_profile(db, user)
        edu = Education(
            profile_id=profile.profile_id,
            institution=payload.institution.strip(),
            degree=(payload.degree or "").strip() or None,
            field_of_study=(payload.field_of_study or "").strip() or None,
            start_date=_parse_optional_date(payload.start_date),
            end_date=_parse_optional_date(payload.end_date),
            gpa=payload.gpa,
        )
        db.add(edu)
        await db.commit()
        return await ProfileService.get_full_profile(db, user)

    @staticmethod
    async def update_education(
        db: AsyncSession, user: User, edu_id: str, payload: EducationPayload
    ) -> Dict[str, Any]:
        profile = await ProfileService.get_or_create_profile(db, user)
        res = await db.execute(
            select(Education).where(
                Education.edu_id == edu_id, Education.profile_id == profile.profile_id
            )
        )
        edu = res.scalar_one_or_none()
        if not edu:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Education entry not found."
            )
        edu.institution = payload.institution.strip()
        edu.degree = (payload.degree or "").strip() or None
        edu.field_of_study = (payload.field_of_study or "").strip() or None
        edu.start_date = _parse_optional_date(payload.start_date)
        edu.end_date = _parse_optional_date(payload.end_date)
        edu.gpa = payload.gpa
        await db.commit()
        return await ProfileService.get_full_profile(db, user)

    @staticmethod
    async def delete_education(
        db: AsyncSession, user: User, edu_id: str
    ) -> Dict[str, Any]:
        profile = await ProfileService.get_or_create_profile(db, user)
        res = await db.execute(
            select(Education).where(
                Education.edu_id == edu_id, Education.profile_id == profile.profile_id
            )
        )
        edu = res.scalar_one_or_none()
        if edu:
            await db.delete(edu)
            await db.commit()
        return await ProfileService.get_full_profile(db, user)

    @staticmethod
    async def add_experience(
        db: AsyncSession, user: User, payload: ExperiencePayload
    ) -> Dict[str, Any]:
        profile = await ProfileService.get_or_create_profile(db, user)
        exp = Experience(
            profile_id=profile.profile_id,
            company=payload.company.strip(),
            title=payload.title.strip(),
            location=(payload.location or "").strip() or None,
            start_date=_parse_optional_date(payload.start_date),
            end_date=None if payload.is_current else _parse_optional_date(payload.end_date),
            is_current=payload.is_current,
            bullets=[b.strip() for b in (payload.bullets or []) if b.strip()],
        )
        db.add(exp)
        await db.commit()
        return await ProfileService.get_full_profile(db, user)

    @staticmethod
    async def update_experience(
        db: AsyncSession, user: User, exp_id: str, payload: ExperiencePayload
    ) -> Dict[str, Any]:
        profile = await ProfileService.get_or_create_profile(db, user)
        res = await db.execute(
            select(Experience).where(
                Experience.exp_id == exp_id, Experience.profile_id == profile.profile_id
            )
        )
        exp = res.scalar_one_or_none()
        if not exp:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Experience entry not found."
            )
        exp.company = payload.company.strip()
        exp.title = payload.title.strip()
        exp.location = (payload.location or "").strip() or None
        exp.start_date = _parse_optional_date(payload.start_date)
        exp.end_date = None if payload.is_current else _parse_optional_date(payload.end_date)
        exp.is_current = payload.is_current
        exp.bullets = [b.strip() for b in (payload.bullets or []) if b.strip()]
        await db.commit()
        return await ProfileService.get_full_profile(db, user)

    @staticmethod
    async def delete_experience(
        db: AsyncSession, user: User, exp_id: str
    ) -> Dict[str, Any]:
        profile = await ProfileService.get_or_create_profile(db, user)
        res = await db.execute(
            select(Experience).where(
                Experience.exp_id == exp_id, Experience.profile_id == profile.profile_id
            )
        )
        exp = res.scalar_one_or_none()
        if exp:
            await db.delete(exp)
            await db.commit()
        return await ProfileService.get_full_profile(db, user)

    @staticmethod
    async def add_skills(
        db: AsyncSession, user: User, skill_names: List[str]
    ) -> Dict[str, Any]:
        profile = await ProfileService.get_or_create_profile(db, user)
        current = list(profile.skills or [])
        seen = {s.lower() for s in current}
        for name in skill_names:
            val = (name or "").strip()
            if val and val.lower() not in seen:
                seen.add(val.lower())
                current.append(val)
        profile.skills = current
        await db.commit()
        return await ProfileService.get_full_profile(db, user)
