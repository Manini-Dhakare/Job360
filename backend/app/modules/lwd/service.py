"""Service Layer for LWD Integration Bridge"""
import hashlib
import hmac
import uuid
from datetime import datetime
from typing import List, Optional, Tuple
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.validators import validate_http_url
from app.core.config import settings
from app.modules.auth.models import User
from app.modules.jobs.models import Job
from app.modules.profiles.models import Profile
from app.modules.resumes.models import Resume
from app.modules.admin.models import AuditLog, CandidatePrivacy, LwdCompany, LwdSyncLog
from app.modules.lwd.schemas import (
    LwdCandidateStatusWebhook,
    LwdConsentPayload,
    LwdEligibleCandidate,
    LwdPublishedJobPayload,
)


def verify_lwd_signature(raw_body: bytes, signature_header: Optional[str]) -> bool:
    """Verify HMAC-SHA256 signature from LWD using LWD_WEBHOOK_SECRET (fail-closed)."""
    secret = (settings.LWD_WEBHOOK_SECRET or "").strip()
    if not secret or not signature_header:
        return False
    expected = hmac.new(
        secret.encode("utf-8"),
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
        .outerjoin(CandidatePrivacy, CandidatePrivacy.user_id == User.user_id)
        .where(
            User.status == "ACTIVE",
            Profile.employer_discoverable.is_(True),
            or_(
                CandidatePrivacy.user_id.is_(None),
                (
                    CandidatePrivacy.discoverable_by_employers.is_(True)
                    & CandidatePrivacy.visibility_consent_given.is_(True)
                    & CandidatePrivacy.opted_out_at.is_(None)
                ),
            ),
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
                noticePeriodDays=privacy.notice_period_days if privacy else 0,
                primaryResumeId=str(primary_resume_id) if primary_resume_id else None,
                consent=LwdConsentPayload(
                    discoverableInLwd=privacy.discoverable_by_employers if privacy else True,
                    allowResumeView=privacy.allow_resume_view if privacy else True,
                    allowContactUnlock=privacy.allow_contact_unlock if privacy else False,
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
    """Verify consent and approved company authorization before returning resume metadata."""
    try:
        res_uuid = uuid.UUID(str(resume_id))
    except ValueError:
        return None, "Resume not found"

    if not company_id or not company_id.strip():
        return None, "Approved company_id is required to access candidate resumes"

    try:
        comp_uuid = uuid.UUID(company_id.strip())
    except ValueError:
        return None, "Invalid company_id"

    company = (
        await db.execute(
            select(LwdCompany).where(
                LwdCompany.company_id == comp_uuid,
                LwdCompany.verification_status == "APPROVED",
            )
        )
    ).scalar_one_or_none()
    if not company:
        return None, "Company is not verified or authorized to view resumes"

    stmt = (
        select(Resume, Profile, CandidatePrivacy)
        .join(Profile, Profile.profile_id == Resume.profile_id)
        .join(CandidatePrivacy, CandidatePrivacy.user_id == Profile.user_id)
        .where(Resume.resume_id == res_uuid)
    )
    row = (await db.execute(stmt)).first()
    if not row:
        return None, "Resume not found"

    resume, profile, privacy = row
    if not (
        profile.employer_discoverable
        and privacy.discoverable_by_employers
        and privacy.visibility_consent_given
        and privacy.allow_resume_view
        and privacy.opted_out_at is None
    ):
        return None, "Candidate has not consented to resume viewing"

    authorized_ids = privacy.authorized_company_ids or []
    if authorized_ids and str(comp_uuid) not in {str(x) for x in authorized_ids}:
        return None, "Company is not authorized to view this resume"

    db.add(
        AuditLog(
            user_id=privacy.user_id,
            action="LWD_RESUME_ACCESS",
            resource=f"resume:{res_uuid}",
            details={"company_id": str(comp_uuid)},
        )
    )
    await db.commit()
    return resume, None


async def apply_candidate_status_webhook(
    db: AsyncSession,
    payload: LwdCandidateStatusWebhook,
) -> bool:
    """Apply status/notice-period updates from LWD webhook."""
    try:
        candidate_uuid = uuid.UUID(str(payload.job360CandidateId))
    except ValueError:
        return False

    privacy = (
        await db.execute(
            select(CandidatePrivacy).where(
                CandidatePrivacy.user_id == candidate_uuid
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


async def upsert_lwd_jobs(
    db: AsyncSession,
    jobs_payload: List[LwdPublishedJobPayload],
    trigger_type: str = "WEBHOOK",
) -> dict:
    """Idempotently upsert published LWD jobs into Job360's jobs table."""
    created_count = 0
    updated_count = 0
    base_url = (settings.LWD_API_BASE_URL or "http://localhost:5173").rstrip("/")

    for item in jobs_payload:
        dedup_hash = hashlib.md5(f"lwd:{item.lwdJobId}".encode("utf-8")).hexdigest()
        existing = (
            await db.execute(select(Job).where(Job.deduplication_hash == dedup_hash))
        ).scalar_one_or_none()

        is_remote = (item.workMode or "").upper() == "REMOTE"
        job_status = "ACTIVE" if item.status.upper() in ("ACTIVE", "PUBLISHED") else "CLOSED"
        fallback_url = f"{base_url}/jobs/{item.lwdJobId}"
        try:
            source_url = validate_http_url(item.applyUrl) or fallback_url
        except ValueError:
            source_url = fallback_url

        if existing:
            existing.title = item.title
            existing.company_name = item.companyName
            existing.description = item.description
            existing.location = item.location
            existing.is_remote = is_remote
            existing.min_yoe = item.experienceMin or 0
            existing.source_url = source_url
            existing.status = job_status
            existing.synced_at = datetime.utcnow()
            updated_count += 1
        else:
            db.add(
                Job(
                    title=item.title,
                    company_name=item.companyName,
                    description=item.description,
                    location=item.location,
                    is_remote=is_remote,
                    min_yoe=item.experienceMin or 0,
                    source_url=source_url,
                    source_platform="LWD",
                    deduplication_hash=dedup_hash,
                    status=job_status,
                    posted_at=datetime.utcnow(),
                    synced_at=datetime.utcnow(),
                )
            )
            created_count += 1

    db.add(
        LwdSyncLog(
            mode="LIVE",
            direction="JOB_PULL",
            trigger_type=trigger_type,
            status="SUCCESS",
            fetched_count=len(jobs_payload),
            created_count=created_count,
            updated_count=updated_count,
            duration_ms=0,
        )
    )
    await db.commit()
    return {
        "fetched_count": len(jobs_payload),
        "created_count": created_count,
        "updated_count": updated_count,
    }


async def notify_lwd_candidate_updated(db: AsyncSession, user_id: str) -> None:
    """Best-effort, non-blocking push to LWD webhook when a candidate opts in/updates."""
    if not settings.LWD_API_BASE_URL:
        return
    try:
        import json
        import httpx

        target_uuid = uuid.UUID(str(user_id))
        stmt = (
            select(User, Profile, CandidatePrivacy)
            .join(Profile, Profile.user_id == User.user_id)
            .outerjoin(CandidatePrivacy, CandidatePrivacy.user_id == User.user_id)
            .where(
                User.user_id == target_uuid,
                User.status == "ACTIVE",
                Profile.employer_discoverable.is_(True),
                or_(
                    CandidatePrivacy.user_id.is_(None),
                    (
                        CandidatePrivacy.discoverable_by_employers.is_(True)
                        & CandidatePrivacy.visibility_consent_given.is_(True)
                        & CandidatePrivacy.opted_out_at.is_(None)
                    ),
                ),
            )
        )
        row = (await db.execute(stmt)).first()
        match = None
        if row:
            user_obj, profile, privacy = row
            resume_stmt = (
                select(Resume.resume_id)
                .where(Resume.profile_id == profile.profile_id)
                .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
                .limit(1)
            )
            primary_resume_id = (await db.execute(resume_stmt)).scalar_one_or_none()
            match = LwdEligibleCandidate(
                job360CandidateId=str(user_obj.user_id),
                studentRegId=user_obj.student_reg_id,
                fullName=profile.full_name,
                headline=profile.headline,
                targetRole=profile.target_role,
                yoe=float(profile.yoe) if profile.yoe is not None else None,
                location=profile.location,
                remotePref=profile.remote_pref,
                skills=profile.skills or [],
                noticePeriodDays=privacy.notice_period_days if privacy else 0,
                primaryResumeId=str(primary_resume_id) if primary_resume_id else None,
                consent=LwdConsentPayload(
                    discoverableInLwd=privacy.discoverable_by_employers if privacy else True,
                    allowResumeView=privacy.allow_resume_view if privacy else True,
                    allowContactUnlock=privacy.allow_contact_unlock if privacy else False,
                ),
                updatedAt=profile.updated_at,
            )
        payload = (
            {"event": "candidate.updated", "candidate": match.model_dump(mode="json")}
            if match
            else {"event": "candidate.consent_revoked", "job360CandidateId": str(user_id)}
        )
        raw_body = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if settings.LWD_WEBHOOK_SECRET:
            headers["x-job360-signature"] = hmac.new(
                settings.LWD_WEBHOOK_SECRET.encode("utf-8"),
                raw_body,
                hashlib.sha256,
            ).hexdigest()

        webhook_url = f"{settings.LWD_API_BASE_URL.rstrip('/')}/api/integrations/job360/webhook"
        async with httpx.AsyncClient(timeout=3.0) as client:
            await client.post(webhook_url, content=raw_body, headers=headers)
    except Exception:
        # Never block student registration or profile updates if LWD is offline
        pass
