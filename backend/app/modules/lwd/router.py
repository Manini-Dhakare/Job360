"""FastAPI Router for LWD (Last Working Day) Integration Bridge"""
import hmac
import uuid
from datetime import datetime
from typing import Optional, Union
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.responses import standard_success_response
from app.core.config import settings
from app.core.database import get_db_session
from app.modules.lwd.schemas import (
    LwdCandidateStatusWebhook,
    LwdJobSyncRequest,
    LwdPaymentRecordRequest,
    LwdPublishedJobPayload,
)
from app.modules.lwd.service import (
    apply_candidate_status_webhook,
    fetch_eligible_candidates,
    get_authorized_resume,
    upsert_lwd_jobs,
    verify_lwd_signature,
)

router = APIRouter()


def require_lwd_api_key(
    x_lwd_api_key: Optional[str] = Header(default=None),
    x_api_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
) -> None:
    """Authenticate service-to-service requests from LWD (fail-closed)."""
    expected = (settings.LWD_API_KEY or "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LWD integration API key is not configured.",
        )
    bearer = (
        authorization[7:].strip()
        if authorization and authorization.startswith("Bearer ")
        else None
    )
    provided = (x_lwd_api_key or x_api_key or bearer or "").strip()
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid LWD API key",
        )


@router.get("/candidates/eligible", dependencies=[Depends(require_lwd_api_key)])
async def list_eligible_candidates(
    updated_since: Optional[datetime] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db_session),
):
    """Return active, consented candidates for LWD synchronization."""
    candidates = await fetch_eligible_candidates(db, updated_since=updated_since, limit=limit)
    return standard_success_response(
        data={
            "candidates": [c.model_dump(mode="json") for c in candidates],
            "count": len(candidates),
        }
    )


@router.get("/resumes/{resume_id}/signed-access", dependencies=[Depends(require_lwd_api_key)])
async def get_resume_signed_access(
    resume_id: uuid.UUID,
    company_id: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db_session),
):
    """Verify consent and company authorization before returning resume access."""
    resume, error = await get_authorized_resume(db, resume_id=str(resume_id), company_id=company_id)
    if error:
        code = status.HTTP_404_NOT_FOUND if error == "Resume not found" else status.HTTP_403_FORBIDDEN
        raise HTTPException(status_code=code, detail=error)

    return standard_success_response(
        data={
            "resume_id": str(resume.resume_id),
            "title": resume.title,
            "file_url": resume.file_url,
        }
    )


@router.post("/webhooks/candidate-status")
async def candidate_status_webhook(
    request: Request,
    payload: LwdCandidateStatusWebhook,
    x_lwd_signature: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db_session),
):
    """Receive candidate status / notice-period updates from LWD."""
    raw_body = await request.body()
    if not verify_lwd_signature(raw_body, x_lwd_signature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid LWD webhook signature",
        )

    updated = await apply_candidate_status_webhook(db, payload)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")

    return standard_success_response(data={"updated": True, "job360CandidateId": payload.job360CandidateId})


@router.post("/jobs/sync", dependencies=[Depends(require_lwd_api_key)])
async def sync_lwd_jobs(
    payload: Union[LwdJobSyncRequest, LwdPublishedJobPayload],
    db: AsyncSession = Depends(get_db_session),
):
    """Idempotently upsert one or more published LWD jobs into Job360's jobs table."""
    jobs_list = payload.jobs if isinstance(payload, LwdJobSyncRequest) else [payload]
    result = await upsert_lwd_jobs(db, jobs_list, trigger_type="LWD_PUSH")
    return standard_success_response(data=result)


@router.delete("/jobs/{job360_job_id}", dependencies=[Depends(require_lwd_api_key)])
async def delete_lwd_job(
    job360_job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db_session),
):
    """Close/remove a synced LWD job in Job360."""
    from sqlalchemy import select
    from app.modules.jobs.models import Job

    job = (
        await db.execute(
            select(Job).where(Job.job_id == job360_job_id, Job.source_platform == "LWD")
        )
    ).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    job.status = "CLOSED"
    await db.commit()
    return standard_success_response(data={"deleted": True, "job360JobId": str(job360_job_id)})


@router.get("/plans", dependencies=[Depends(require_lwd_api_key)])
async def list_lwd_plans(db: AsyncSession = Depends(get_db_session)):
    """Return active SubscriptionPlans managed by Master Admin for LWD."""
    from sqlalchemy import select
    from app.modules.billing.models import SubscriptionPlan

    plans = (
        await db.execute(
            select(SubscriptionPlan)
            .where(SubscriptionPlan.is_active.is_(True))
            .order_by(SubscriptionPlan.price_inr.asc())
        )
    ).scalars().all()
    return standard_success_response(
        data={
            "plans": [
                {
                    "plan_id": str(p.plan_id),
                    "name": p.name,
                    "slug": p.slug,
                    "price_inr": p.price_inr,
                    "duration_label": p.duration_label,
                    "duration_days": p.duration_days,
                    "credits_quota": p.credits_quota,
                    "features": p.features or [],
                }
                for p in plans
            ]
        }
    )


@router.post("/payments/record", dependencies=[Depends(require_lwd_api_key)])
async def record_lwd_employer_payment(
    payload: LwdPaymentRecordRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """Record an LWD employer Razorpay payment into Master Admin's unified ledger."""
    from sqlalchemy import select
    from app.modules.billing.models import PaymentTransaction

    payment_id = (payload.razorpay_payment_id or payload.payment_id or "").strip()
    if not payment_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="payment_id is required")

    existing = (
        await db.execute(select(PaymentTransaction).where(PaymentTransaction.gateway_payment_id == payment_id))
    ).scalar_one_or_none()
    if existing:
        return standard_success_response(data={"recorded": True, "already_processed": True, "payment_id": payment_id})

    db.add(
        PaymentTransaction(
            user_id=None,
            source="LWD",
            payer_name=payload.company_name.strip() or "Company",
            plan_name=payload.plan_slug.strip() or "plan",
            gross_amount=payload.amount_inr,
            discount_amount=0,
            tax_gst_amount=0,
            gateway_fee=0,
            net_amount=payload.amount_inr,
            currency="INR",
            gateway="RAZORPAY",
            gateway_payment_id=payment_id,
            status="SUCCESSFUL",
            invoice_no=f"LWD-{uuid.uuid4().hex[:12].upper()}",
        )
    )
    await db.commit()
    return standard_success_response(data={"recorded": True, "payment_id": payment_id})
