"""Profile Domain Service Layer"""
import asyncio
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.validators import read_upload_bounded, sanitize_upload_filename, validate_http_url
from app.modules.auth.models import User
from app.modules.profiles.health_score import compute_resume_health_score
from app.modules.profiles.models import Education, Experience, Profile
from app.modules.profiles.resume_autofill import extract_profile_from_resume_text
from app.modules.profiles.schemas import (
    EducationPayload,
    ExperiencePayload,
    ProfileUpdateRequest,
)
from app.modules.resumes.models import Resume
from app.modules.resumes.service import MAX_RESUME_BYTES, parse_resume_bytes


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
            try:
                async with db.begin_nested():
                    profile = Profile(
                        user_id=user.user_id,
                        target_role=None,
                        yoe=0.0,
                        location=None,
                        remote_pref="REMOTE",
                        skills=[],
                        equal_employment={},
                    )
                    db.add(profile)
                await db.commit()
                await db.refresh(profile)
            except IntegrityError:
                await db.rollback()
                profile = (await db.execute(select(Profile).where(Profile.user_id == user.user_id))).scalar_one()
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

        resume_res = await db.execute(
            select(Resume)
            .where(Resume.profile_id == profile.profile_id)
            .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
        )
        active_resume = resume_res.scalars().first()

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
        resume_health = compute_resume_health_score(resume=active_resume)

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
            "resume_health": resume_health,
            "active_resume": (
                {
                    "resume_id": str(active_resume.resume_id),
                    "title": active_resume.title,
                    "created_at": active_resume.created_at.isoformat(),
                }
                if active_resume
                else None
            ),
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
                cleaned_val = data[field].strip()
                if field in ("target_role", "location") and not cleaned_val:
                    setattr(profile, field, None)
                else:
                    setattr(profile, field, cleaned_val)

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
        profile.updated_at = datetime.utcnow()
        await db.commit()
        return await ProfileService.get_full_profile(db, user)

    @staticmethod
    async def update_education(
        db: AsyncSession, user: User, edu_id: str, payload: EducationPayload
    ) -> Dict[str, Any]:
        try:
            edu_uuid = uuid.UUID(str(edu_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid education ID.") from exc
        profile = await ProfileService.get_or_create_profile(db, user)
        res = await db.execute(
            select(Education).where(
                Education.edu_id == edu_uuid, Education.profile_id == profile.profile_id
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
        profile.updated_at = datetime.utcnow()
        await db.commit()
        return await ProfileService.get_full_profile(db, user)

    @staticmethod
    async def delete_education(
        db: AsyncSession, user: User, edu_id: str
    ) -> Dict[str, Any]:
        try:
            edu_uuid = uuid.UUID(str(edu_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid education ID.") from exc
        profile = await ProfileService.get_or_create_profile(db, user)
        res = await db.execute(
            select(Education).where(
                Education.edu_id == edu_uuid, Education.profile_id == profile.profile_id
            )
        )
        edu = res.scalar_one_or_none()
        if edu:
            await db.delete(edu)
            profile.updated_at = datetime.utcnow()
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
        profile.updated_at = datetime.utcnow()
        await db.commit()
        return await ProfileService.get_full_profile(db, user)

    @staticmethod
    async def update_experience(
        db: AsyncSession, user: User, exp_id: str, payload: ExperiencePayload
    ) -> Dict[str, Any]:
        try:
            exp_uuid = uuid.UUID(str(exp_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid experience ID.") from exc
        profile = await ProfileService.get_or_create_profile(db, user)
        res = await db.execute(
            select(Experience).where(
                Experience.exp_id == exp_uuid, Experience.profile_id == profile.profile_id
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
        profile.updated_at = datetime.utcnow()
        await db.commit()
        return await ProfileService.get_full_profile(db, user)

    @staticmethod
    async def delete_experience(
        db: AsyncSession, user: User, exp_id: str
    ) -> Dict[str, Any]:
        try:
            exp_uuid = uuid.UUID(str(exp_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid experience ID.") from exc
        profile = await ProfileService.get_or_create_profile(db, user)
        res = await db.execute(
            select(Experience).where(
                Experience.exp_id == exp_uuid, Experience.profile_id == profile.profile_id
            )
        )
        exp = res.scalar_one_or_none()
        if exp:
            await db.delete(exp)
            profile.updated_at = datetime.utcnow()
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

    @staticmethod
    async def autofill_from_resume(
        db: AsyncSession, user: User, file: UploadFile, replace: bool = False
    ) -> Dict[str, Any]:
        """Parse an uploaded PDF/DOCX resume and autofill profile, education, experience, and skills."""
        content = await read_upload_bounded(file, MAX_RESUME_BYTES, label="Resume file")

        filename = sanitize_upload_filename(file.filename, default="resume.pdf")
        parsed = await asyncio.to_thread(parse_resume_bytes, filename, content)
        extracted = await extract_profile_from_resume_text(
            parsed["raw_text"],
            parsed.get("parsed_json", {}).get("skills", []),
        )
        if extracted.get("is_resume") is False:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="This file does not look like a resume. Please upload a valid CV or resume (PDF or DOCX).",
            )

        profile = await ProfileService.get_or_create_profile(db, user)

        scalar_limits = {
            "full_name": 255,
            "phone": 50,
            "linkedin_url": 500,
            "headline": 255,
            "bio": 4000,
            "location": 500,
        }
        for field, max_len in scalar_limits.items():
            raw_val = extracted.get(field)
            val = raw_val.strip() if isinstance(raw_val, str) else ""
            if field == "linkedin_url" and val:
                try:
                    val = validate_http_url(val) or ""
                except ValueError:
                    val = ""
            if replace:
                setattr(profile, field, val[:max_len] if val else None)
            elif val:
                setattr(profile, field, val[:max_len])

        if extracted.get("yoe") is not None:
            try:
                yoe_val = float(extracted["yoe"])
                if 0.0 <= yoe_val <= 60.0:
                    profile.yoe = yoe_val
            except (TypeError, ValueError):
                if replace:
                    profile.yoe = 0.0
        elif replace:
            profile.yoe = 0.0

        # Replace or merge skills case-insensitively
        extracted_skills: List[str] = []
        seen_extracted = set()
        raw_skills_list = extracted.get("skills")
        for s in (raw_skills_list if isinstance(raw_skills_list, list) else []):
            if isinstance(s, (dict, list)):
                continue
            val = str(s).strip()
            if val and val.lower() not in seen_extracted:
                seen_extracted.add(val.lower())
                extracted_skills.append(val)

        if replace:
            profile.skills = extracted_skills
            await db.execute(delete(Education).where(Education.profile_id == profile.profile_id))
            await db.execute(delete(Experience).where(Experience.profile_id == profile.profile_id))
            existing_edu_keys = set()
            existing_exp_keys = set()
        else:
            merged_skills = list(profile.skills or [])
            seen_skills = {s.lower() for s in merged_skills}
            for val in extracted_skills:
                if val.lower() not in seen_skills:
                    seen_skills.add(val.lower())
                    merged_skills.append(val)
            profile.skills = merged_skills

            existing_edu_res = await db.execute(
                select(Education).where(Education.profile_id == profile.profile_id)
            )
            existing_edu_keys = {
                (e.institution.strip().lower(), (e.degree or "").strip().lower())
                for e in existing_edu_res.scalars().all()
            }
            existing_exp_res = await db.execute(
                select(Experience).where(Experience.profile_id == profile.profile_id)
            )
            existing_exp_keys = {
                (ex.company.strip().lower(), ex.title.strip().lower())
                for ex in existing_exp_res.scalars().all()
            }
        # Insert Education entries
        raw_edu_list = extracted.get("education")
        for item in (raw_edu_list if isinstance(raw_edu_list, list) else []):
            if not isinstance(item, dict):
                continue
            inst = (str(item.get("institution") or "")).strip()[:255]
            deg = (str(item.get("degree") or "")).strip()[:255]
            if not inst or (inst.lower(), deg.lower()) in existing_edu_keys:
                continue
            gpa_val: Optional[float] = None
            if item.get("gpa") is not None:
                try:
                    raw_gpa = float(item["gpa"])
                    if 0.0 <= raw_gpa <= 100.0:
                        gpa_val = round(raw_gpa, 2)
                except (TypeError, ValueError):
                    pass
            fos = item.get("field_of_study")
            db.add(
                Education(
                    profile_id=profile.profile_id,
                    institution=inst,
                    degree=deg or None,
                    field_of_study=str(fos).strip()[:255] if isinstance(fos, str) and fos.strip() else None,
                    start_date=_parse_optional_date(str(item["start_date"]) if item.get("start_date") is not None else None),
                    end_date=_parse_optional_date(str(item["end_date"]) if item.get("end_date") is not None else None),
                    gpa=gpa_val,
                )
            )
            existing_edu_keys.add((inst.lower(), deg.lower()))

        # Insert Experience entries
        for item in extracted.get("experience") or []:
            company = (item.get("company") or "").strip()[:255]
            title = (item.get("title") or "").strip()[:255]
            if not company or not title or (company.lower(), title.lower()) in existing_exp_keys:
                continue
            is_cur = bool(item.get("is_current"))
            bullets = [str(b).strip() for b in (item.get("bullets") or []) if str(b).strip()]
            db.add(
                Experience(
                    profile_id=profile.profile_id,
                    company=company,
                    title=title,
                    location=(item.get("location") or "").strip()[:255] or None,
                    start_date=_parse_optional_date(item.get("start_date")),
                    end_date=None if is_cur else _parse_optional_date(item.get("end_date")),
                    is_current=is_cur,
                    bullets=bullets,
                )
            )
            existing_exp_keys.add((company.lower(), title.lower()))

        profile.updated_at = datetime.utcnow()

        # Also save this uploaded resume and set it as primary so it appears in the Resume card
        await db.execute(
            update(Resume)
            .where(Resume.profile_id == profile.profile_id)
            .values(is_primary=False)
        )
        upload_dir = Path("uploads") / str(user.user_id)
        upload_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4().hex}_{filename}"
        file_path = upload_dir / stored_name
        if not file_path.resolve().is_relative_to(upload_dir.resolve()):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file path.")
        file_path.write_bytes(content)

        resume_record = Resume(
            profile_id=profile.profile_id,
            title=Path(filename).stem,
            file_url=str(file_path),
            raw_text=parsed["raw_text"],
            parsed_json=parsed.get("parsed_json", {}),
            is_primary=True,
        )
        db.add(resume_record)
        await db.commit()
        await db.refresh(resume_record)

        full_profile = await ProfileService.get_full_profile(db, user)
        full_profile["active_resume"] = {
            "resume_id": str(resume_record.resume_id),
            "title": resume_record.title,
            "created_at": resume_record.created_at.isoformat(),
        }
        return full_profile
