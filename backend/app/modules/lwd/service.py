"""Service Layer for LWD Integration Bridge"""
import hashlib
import hmac
from datetime import datetime
from typing import List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.auth.models import User
from app.modules.profiles.models import Profile
from app.modules.resumes.models import Resume
from app.modules.admin.models import AuditLog, CandidatePrivacy
from app.modules.lwd.schemas import (
    LwdCandidateStatusWebhook,
    LwdConsentPayload,
    LwdEligibleCandidate,
)


def verify_lwd_signature(raw_body: bytes, signature_header: Optional[str]) -> bool:
    """Verify HMAC-SHA256 signature from LWD using LWD_WEBHOOK_SECRET."""
    if not settings.LWD_WEBHOOK_SECRET:
        return True  # Allow in local dev when secret is not configured
    if not signature_header:
        return False
    expected = hmac.new(
        settings.LWD_WEBHOOK_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


async def fetch_eligible_candidates(
    db: AsyncSession,
    updated_since: Optional[datetime] = None,
    limit: int = 100,
) -> List[LwdEligibleCandidate]:
    """Return active, consented candidates for LWD synchronization (no raw PII)."""
    stmt = (
        select(User, Profile, CandidatePrivacy)
        .join(Profile, Profile.user_id == User.user_id)
        .join(CandidatePrivacy, CandidatePrivacy.user_id == User.user_id)
        .where(
            User.status == "ACTIVE",
            Profile.employer_discoverable.is_(True),
            CandidatePrivacy.discoverable_by_employers.is_(True),
            CandidatePrivacy.visibility_consent_given.is_(True),
            CandidatePrivacy.opted_out_at.is_(None),
        )
        .order_by(Profile.updated_at.asc())
        .limit(limit)
    )
    if updated_since is not None:
        stmt = stmt.where(Profile.updated_at >= updated_since)

    rows = (await db.execute(stmt)).all()
    results: List[LwdEligibleCandidate] = []

    for user, profile, privacy in rows:
        resume_stmt = (
            select(Resume.resume_id)
            .where(Resume.profile_id == profile.profile_id)
            .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
            .limit(1)
        )
        primary_resume_id = (await db.execute(resume_stmt)).scalar_one_or_none()

        results.append(
            LwdEligibleCandidate(
                job360CandidateId=str(user.user_id),
                studentRegId=user.student_reg_id,
                fullName=profile.full_name,
                headline=profile.headline,
                targetRole=profile.target_role,
                yoe=float(profile.yoe) if profile.yoe is not None else None,
                location=profile.location,
                remotePref=profile.remote_pref,
                skills=profile.skills or [],
                noticePeriodDays=privacy.notice_period_days,
                primaryResumeId=str(primary_resume_id) if primary_resume_id else None,
                consent=LwdConsentPayload(
                    discoverableInLwd=privacy.discoverable_by_employers,
                    allowResumeView=privacy.allow_resume_view,
                    allowContactUnlock=privacy.allow_contact_unlock,
                ),
                updatedAt=profile.updated_at,
            )
        )
    return results


async def get_authorized_resume(
    db: AsyncSession,
    resume_id: str,
    company_id: Optional[str] = None,
) -> Tuple[Optional[Resume], Optional[str]]:
    """Verify consent and company authorization before returning resume metadata."""
    stmt = (
        select(Resume, Profile, CandidatePrivacy)
        .join(Profile, Profile.profile_id == Resume.profile_id)
        .join(CandidatePrivacy, CandidatePrivacy.user_id == Profile.user_id)
        .where(Resume.resume_id == resume_id)
    )
    row = (await db.execute(stmt)).first()
    if not row:
        return None, "Resume not found"

    resume, _profile, privacy = row
    if not (
        privacy.discoverable_by_employers
        and privacy.visibility_consent_given
        and privacy.allow_resume_view
        and privacy.opted_out_at is None
    ):
        return None, "Candidate has not consented to resume viewing"

    authorized_ids = privacy.authorized_company_ids or []
    if authorized_ids and company_id not in authorized_ids:
        return None, "Company is not authorized to view this resume"

    db.add(
        AuditLog(
            user_id=privacy.user_id,
            action="LWD_RESUME_ACCESS",
            resource=f"resume:{resume_id}",
            details={"company_id": company_id},
        )
    )
    await db.commit()
    return resume, None


async def apply_candidate_status_webhook(
    db: AsyncSession,
    payload: LwdCandidateStatusWebhook,
) -> bool:
    """Apply status/notice-period updates from LWD webhook."""
    privacy = (
        await db.execute(
            select(CandidatePrivacy).where(
                CandidatePrivacy.user_id == payload.job360CandidateId
            )
        )
    ).scalar_one_or_none()
    if not privacy:
        return False

    if payload.noticePeriodDays is not None:
        privacy.notice_period_days = payload.noticePeriodDays
    if payload.source in ("job360", "lwd", "hybrid"):
        privacy.source = payload.source
    if payload.discoverableInLwd is not None:
        privacy.discoverable_by_employers = payload.discoverableInLwd
        if not payload.discoverableInLwd:
            privacy.opted_out_at = datetime.utcnow()

    await db.commit()
    return True
