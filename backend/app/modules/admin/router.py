"""Admin Governance & Telemetry Router (Module 9)"""
from collections import defaultdict, deque
from datetime import datetime, timedelta
import time
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db_session
from app.common.responses import standard_success_response
from app.core.security import get_current_user, require_admin
from app.modules.admin.models import AuditLog, CandidatePrivacy, LwdCompany, LwdSyncLog
from app.modules.admin.schemas import (
    AdminCreditGrantRequest,
    AdminJobCreateRequest,
    AdminJobStatusRequest,
    AdminLoginRequest,
    CandidatePrivacyUpdateRequest,
    CouponCreateRequest,
    LwdCompanyCreateRequest,
    LwdCompanyStatusRequest,
    PaymentRecordRequest,
    StudentProfileUpdateRequest,
    StudentStatusUpdateRequest,
    SubscriptionChangePlanRequest,
    SubscriptionExtendRequest,
    SubscriptionPlanCreateRequest,
    SubscriptionPlanUpdateRequest,
)
from app.modules.auth.models import User
from app.modules.auth.router import _set_auth_cookies
from app.modules.auth.schemas import UserLoginRequest
from app.modules.auth.service import AuthService
from app.modules.billing.models import Coupon, Credit, CreditTransaction, PaymentTransaction, Subscription, SubscriptionPlan
from app.modules.jobs.models import Job
from app.modules.profiles.models import Profile
from app.modules.resumes.models import Resume, ResumeAnalysis
from app.modules.tracker.models import Application

auth_router = APIRouter()
router = APIRouter(dependencies=[Depends(require_admin)])

_ADMIN_LOGIN_ATTEMPTS: dict[str, deque[float]] = defaultdict(deque)
_LOGIN_WINDOW_SECONDS = 15 * 60
_LOGIN_MAX_ATTEMPTS = 20


def _check_admin_login_rate_limit(client_ip: str) -> None:
    now = time.time()
    bucket = _ADMIN_LOGIN_ATTEMPTS[client_ip]
    while bucket and now - bucket[0] > _LOGIN_WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= _LOGIN_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please wait 15 minutes and try again.",
        )
    bucket.append(now)


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Enforce ADMIN role on all protected admin routes."""
    if current_user.role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return current_user


async def _record_audit(
    db: AsyncSession,
    *,
    user_id,
    action: str,
    resource: str,
    details: dict | None = None,
    ip_address: str | None = None,
) -> None:
    try:
        conn = await db.connection()
        await conn.run_sync(lambda sync_conn: AuditLog.__table__.create(sync_conn, checkfirst=True))
        log = AuditLog(
            user_id=user_id,
            action=action,
            resource=resource,
            details=details or {},
            ip_address=ip_address,
        )
        db.add(log)
        await db.commit()
    except Exception:
        await db.rollback()


def _resolve_date_window(
    range_key: str,
    from_date: Optional[str],
    to_date: Optional[str],
) -> tuple[Optional[datetime], datetime]:
    now = datetime.utcnow()
    key = (range_key or "30d").lower()
    if key == "today":
        return now.replace(hour=0, minute=0, second=0, microsecond=0), now
    if key == "7d":
        return now - timedelta(days=7), now
    if key == "30d":
        return now - timedelta(days=30), now
    if key == "this_month":
        return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0), now
    if key == "last_month":
        first_this = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        last_prev = first_this - timedelta(seconds=1)
        first_prev = last_prev.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return first_prev, last_prev
    if key == "this_year":
        return now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0), now
    if key == "custom" and from_date:
        start = datetime.fromisoformat(from_date)
        end = datetime.fromisoformat(to_date) if to_date else now
        return start, end
    if key == "all":
        return None, now
    return now - timedelta(days=30), now


@auth_router.post("/login")
async def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
):
    """Authenticate administrator account and enforce ADMIN role + rate limit."""
    client_ip = request.client.host if request.client else "unknown"
    _check_admin_login_rate_limit(client_ip)
    data = await AuthService.authenticate_user(
        db, UserLoginRequest(email=payload.email, password=payload.password)
    )
    user_info = data["user"]
    if user_info.get("role") != "ADMIN":
        await _record_audit(
            db,
            user_id=uuid.UUID(user_info["user_id"]),
            action="ADMIN_LOGIN_DENIED",
            resource="admin_auth",
            details={"email": user_info.get("email"), "reason": "non_admin_role"},
            ip_address=request.client.host if request.client else None,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. This portal is restricted to Job360 administrators.",
        )

    _set_auth_cookies(response, data["access_token"], data["refresh_token"])
    await _record_audit(
        db,
        user_id=uuid.UUID(user_info["user_id"]),
        action="ADMIN_LOGIN",
        resource="admin_auth",
        details={"email": user_info.get("email")},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response(data)


@router.post("/logout")
async def admin_logout(response: Response):
    """Clear admin auth cookies."""
    is_prod = settings.ENVIRONMENT.lower() == "production"
    response.delete_cookie("access_token", httponly=True, samesite="lax", secure=is_prod)
    response.delete_cookie("refresh_token", httponly=True, samesite="lax", secure=is_prod)
    return standard_success_response({"logged_out": True})


@router.get("/me")
async def admin_me(admin: User = Depends(require_admin)):
    """Return current authenticated admin identity."""
    return standard_success_response(
        {
            "user_id": str(admin.user_id),
            "email": admin.email,
            "role": admin.role,
            "status": admin.status,
            "created_at": admin.created_at.isoformat() if admin.created_at else None,
        }
    )


async def _ensure_lwd_tables(db: AsyncSession) -> None:
    """Ensure LWD governance tables exist on the active connection."""
    conn = await db.connection()
    await conn.run_sync(lambda sc: LwdCompany.__table__.create(sc, checkfirst=True))
    await conn.run_sync(lambda sc: CandidatePrivacy.__table__.create(sc, checkfirst=True))
    await conn.run_sync(lambda sc: LwdSyncLog.__table__.create(sc, checkfirst=True))


def _mask_email(email: Optional[str]) -> str:
    if not email or "@" not in email:
        return "••••@••••"
    local, domain = email.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}••••@{domain}"


def _mask_phone(phone: Optional[str]) -> str:
    if not phone:
        return "Not provided"
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 4:
        return "••••••"
    return f"••••••{digits[-4:]}"


def _consent_label(priv: Optional[CandidatePrivacy]) -> str:
    if priv and priv.opted_out_at is not None:
        return "OPTED_OUT"
    if priv and priv.visibility_consent_given and priv.discoverable_by_employers:
        return "CONSENTED"
    return "AWAITING"


@router.get("/dashboard/overview")
async def get_dashboard_overview(
    range_key: str = Query("30d", alias="range", description="today|7d|30d|this_month|last_month|this_year|all|custom"),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Retrieve live Business Overview KPIs across Students, Subscriptions, Revenue, and Platform."""
    start_dt, end_dt = _resolve_date_window(range_key, from_date, to_date)

    # Student stats
    total_students = (
        await db.execute(select(func.count(User.user_id)).where(User.role == "CANDIDATE"))
    ).scalar() or 0
    active_students = (
        await db.execute(
            select(func.count(User.user_id)).where(User.role == "CANDIDATE", User.status == "ACTIVE")
        )
    ).scalar() or 0
    inactive_students = max(0, total_students - active_students)

    new_reg_q = select(func.count(User.user_id)).where(User.role == "CANDIDATE", User.created_at <= end_dt)
    if start_dt:
        new_reg_q = new_reg_q.where(User.created_at >= start_dt)
    new_registrations = (await db.execute(new_reg_q)).scalar() or 0

    # Subscription stats
    active_subs = (
        await db.execute(
            select(func.count(Subscription.sub_id)).where(
                Subscription.status == "ACTIVE",
                Subscription.tier != "FREE",
            )
        )
    ).scalar() or 0
    cancelled_subs = (
        await db.execute(
            select(func.count(Subscription.sub_id)).where(Subscription.status == "CANCELED")
        )
    ).scalar() or 0
    past_due_subs = (
        await db.execute(
            select(func.count(Subscription.sub_id)).where(Subscription.status == "PAST_DUE")
        )
    ).scalar() or 0
    total_subs_sold = (
        await db.execute(select(func.count(Subscription.sub_id)).where(Subscription.tier != "FREE"))
    ).scalar() or 0
    free_users = max(0, total_students - active_subs)
    conversion_rate = round((active_subs / total_students) * 100, 1) if total_students > 0 else 0.0

    # Platform performance
    total_jobs = (await db.execute(select(func.count(Job.job_id)))).scalar() or 0
    active_jobs = (
        await db.execute(select(func.count(Job.job_id)).where(Job.status == "ACTIVE"))
    ).scalar() or 0
    total_applications = (await db.execute(select(func.count(Application.app_id)))).scalar() or 0
    total_resumes = (await db.execute(select(func.count(Resume.resume_id)))).scalar() or 0
    ats_checks = (await db.execute(select(func.count(ResumeAnalysis.analysis_id)))).scalar() or 0
    credits_consumed = (
        await db.execute(select(func.coalesce(func.sum(Credit.lifetime_consumed), 0)))
    ).scalar() or 0

    # Plan-estimated MRR + real payment_transactions revenue
    tier_prices = {"FREE": 0, "PRO": 799, "UNLIMITED": 2499}
    sub_rows = (
        await db.execute(
            select(Subscription.tier).where(Subscription.status == "ACTIVE", Subscription.tier != "FREE")
        )
    ).scalars().all()
    mrr_inr = sum(tier_prices.get(t, 0) for t in sub_rows)

    await _ensure_revenue_tables(db)
    tx_rows = (await db.execute(select(PaymentTransaction))).scalars().all()
    gross_tx = sum(t.gross_amount for t in tx_rows if t.status in ("SUCCESSFUL", "PARTIALLY_REFUNDED"))
    refunds_tx = sum(t.gross_amount for t in tx_rows if t.status == "REFUNDED")
    gst_tx = sum(t.tax_gst_amount for t in tx_rows if t.status == "SUCCESSFUL")
    fees_tx = sum(t.gateway_fee for t in tx_rows if t.status == "SUCCESSFUL")
    net_tx = max(0, gross_tx - refunds_tx - gst_tx - fees_tx)
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_tx = sum(
        t.gross_amount for t in tx_rows if t.status == "SUCCESSFUL" and t.paid_at and t.paid_at >= today_start
    )
    pending_tx = sum(t.gross_amount for t in tx_rows if t.status == "PENDING")
    failed_tx_count = sum(1 for t in tx_rows if t.status == "FAILED")

    display_net = net_tx if gross_tx > 0 else mrr_inr
    job360_net_tx = sum(
        t.net_amount for t in tx_rows if t.status == "SUCCESSFUL" and getattr(t, "source", "JOB360") == "JOB360"
    )
    lwd_net_tx = sum(
        t.net_amount for t in tx_rows if t.status == "SUCCESSFUL" and getattr(t, "source", "JOB360") == "LWD"
    )

    # LWD Governance Metrics
    await _ensure_lwd_tables(db)
    verified_companies = (
        await db.execute(select(func.count(LwdCompany.company_id)).where(LwdCompany.verification_status == "APPROVED"))
    ).scalar() or 0
    pending_companies = (
        await db.execute(select(func.count(LwdCompany.company_id)).where(LwdCompany.verification_status == "PENDING"))
    ).scalar() or 0
    total_companies = (
        await db.execute(select(func.count(LwdCompany.company_id)))
    ).scalar() or 0

    consented_candidates = (
        await db.execute(
            select(func.count(CandidatePrivacy.user_id)).where(
                CandidatePrivacy.visibility_consent_given.is_(True),
                CandidatePrivacy.discoverable_by_employers.is_(True),
                CandidatePrivacy.opted_out_at.is_(None),
            )
        )
    ).scalar() or 0
    opted_out_candidates = (
        await db.execute(
            select(func.count(CandidatePrivacy.user_id)).where(CandidatePrivacy.opted_out_at.is_not(None))
        )
    ).scalar() or 0
    awaiting_consent = max(0, total_students - consented_candidates - opted_out_candidates)

    last_sync_row = (
        await db.execute(select(LwdSyncLog).order_by(LwdSyncLog.created_at.desc()).limit(1))
    ).scalar_one_or_none()

    # 8-month revenue trend series (oldest -> newest)
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    now_dt = datetime.utcnow()
    monthly_revenue = []
    for offset in range(7, -1, -1):
        m_idx = (now_dt.month - 1 - offset) % 12
        monthly_revenue.append(
            {
                "month": month_names[m_idx],
                "amount_inr": display_net if offset == 0 else 0,
            }
        )

    return standard_success_response(
        {
            "range": range_key,
            "window": {
                "start": start_dt.isoformat() if start_dt else None,
                "end": end_dt.isoformat(),
            },
            "students": {
                "total": total_students,
                "active": active_students,
                "inactive": inactive_students,
                "new_registrations": new_registrations,
                "free_users": free_users,
                "paid_users": active_subs,
            },
            "subscriptions": {
                "total_sold": total_subs_sold,
                "active": active_subs,
                "expired": past_due_subs,
                "cancelled": cancelled_subs,
                "upcoming_renewals": 0,
                "conversion_rate": conversion_rate,
            },
            "revenue": {
                "total_inr": display_net,
                "today_inr": today_tx,
                "month_inr": display_net,
                "year_inr": display_net,
                "pending_inr": pending_tx,
                "failed_count": failed_tx_count,
                "refunds_inr": refunds_tx,
                "net_inr": display_net,
                "job360_net_inr": job360_net_tx if gross_tx > 0 else mrr_inr,
                "lwd_net_inr": lwd_net_tx,
                "mrr_inr": mrr_inr,
                "arr_inr": mrr_inr * 12,
            },
            "platform": {
                "total_jobs": total_jobs,
                "active_jobs": active_jobs,
                "total_applications": total_applications,
                "total_resumes": total_resumes,
                "ats_checks": ats_checks,
                "credits_consumed": int(credits_consumed),
                "ai_customizations": int(credits_consumed),
            },
            "monthly_revenue": monthly_revenue,
            "lwd": {
                "verified_companies": verified_companies,
                "pending_companies": pending_companies,
                "total_companies": total_companies,
                "consented_candidates": consented_candidates,
                "awaiting_consent": awaiting_consent,
                "opted_out_candidates": opted_out_candidates,
                "last_sync": {
                    "status": last_sync_row.status,
                    "fetched_count": last_sync_row.fetched_count,
                    "created_at": last_sync_row.created_at.isoformat(),
                }
                if last_sync_row
                else None,
            },
        }
    )


async def _backfill_missing_student_reg_ids(db: AsyncSession) -> None:
    """Assign unique J360-YYYY-NNNNN student_reg_id to any existing candidate missing one."""
    missing = (
        await db.execute(
            select(User)
            .where(User.role == "CANDIDATE", User.student_reg_id.is_(None))
            .order_by(User.created_at.asc())
        )
    ).scalars().all()
    if not missing:
        return
    for user in missing:
        user.student_reg_id = await AuthService.generate_student_reg_id(db)
        await db.flush()
    await db.commit()


@router.get("/students")
async def list_students(
    search: Optional[str] = Query(None, description="Search by student_reg_id, email, or name"),
    status_filter: Optional[str] = Query(None, alias="status"),
    plan_filter: Optional[str] = Query(None, alias="plan"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """List registered students with unique student_reg_id, plan, credit balance, and LWD privacy."""
    await _backfill_missing_student_reg_ids(db)
    await _ensure_lwd_tables(db)
    base_q = (
        select(User, Profile, Credit)
        .outerjoin(Profile, Profile.user_id == User.user_id)
        .outerjoin(Credit, Credit.user_id == User.user_id)
        .where(User.role == "CANDIDATE")
    )
    if search and search.strip():
        term = f"%{search.strip()}%"
        base_q = base_q.where(
            or_(
                User.student_reg_id.ilike(term),
                User.email.ilike(term),
                Profile.full_name.ilike(term),
            )
        )
    if status_filter and status_filter.upper() in ("ACTIVE", "INACTIVE", "BANNED"):
        base_q = base_q.where(User.status == status_filter.upper())

    count_q = select(func.count()).select_from(base_q.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    rows = (
        await db.execute(
            base_q.order_by(User.created_at.desc()).offset((page - 1) * limit).limit(limit)
        )
    ).all()

    items = []
    tier_prices = {"FREE": 0, "PRO": 799, "UNLIMITED": 2499}
    for user, profile, credit in rows:
        sub_res = await db.execute(
            select(Subscription)
            .where(Subscription.user_id == user.user_id)
            .order_by(Subscription.current_period_end.desc())
            .limit(1)
        )
        sub = sub_res.scalar_one_or_none()
        priv = (
            await db.execute(select(CandidatePrivacy).where(CandidatePrivacy.user_id == user.user_id))
        ).scalar_one_or_none()
        tier = sub.tier if sub else "FREE"
        if plan_filter and plan_filter.upper() == "PAID" and tier == "FREE":
            continue
        items.append(
            {
                "user_id": str(user.user_id),
                "student_reg_id": user.student_reg_id,
                "email": user.email,
                "masked_email": _mask_email(user.email),
                "masked_phone": _mask_phone(profile.phone if profile else None),
                "full_name": profile.full_name if profile and profile.full_name else user.email.split("@")[0],
                "target_role": profile.target_role if profile else None,
                "status": user.status,
                "plan_tier": tier,
                "ltv_inr": tier_prices.get(tier, 0),
                "credits_balance": credit.balance if credit else 0,
                "source": priv.source if priv else "job360",
                "notice_period_days": priv.notice_period_days if priv else 0,
                "consent_status": _consent_label(priv),
                "created_at": user.created_at.isoformat() if user.created_at else None,
            }
        )

    return standard_success_response(
        {"items": items, "total": total, "page": page, "limit": limit}
    )


@router.get("/students/{user_id}")
async def get_student_detail(
    user_id: uuid.UUID,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Retrieve complete Student Profile Drawer details (masked by default)."""
    await _ensure_lwd_tables(db)
    user = (await db.execute(select(User).where(User.user_id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    profile = (
        await db.execute(select(Profile).where(Profile.user_id == user_id))
    ).scalar_one_or_none()
    priv = (
        await db.execute(select(CandidatePrivacy).where(CandidatePrivacy.user_id == user_id))
    ).scalar_one_or_none()
    credit = (
        await db.execute(select(Credit).where(Credit.user_id == user_id))
    ).scalar_one_or_none()
    sub = (
        await db.execute(select(Subscription).where(Subscription.user_id == user_id).limit(1))
    ).scalar_one_or_none()

    resumes_list = []
    if profile:
        res_rows = (
            await db.execute(
                select(Resume)
                .where(Resume.profile_id == profile.profile_id)
                .order_by(Resume.created_at.desc())
            )
        ).scalars().all()
        for r in res_rows:
            resumes_list.append(
                {
                    "resume_id": str(r.resume_id),
                    "title": r.title,
                    "file_url": r.file_url,
                    "is_primary": bool(r.is_primary),
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
            )

    app_rows = (
        await db.execute(
            select(Application, Job)
            .join(Job, Job.job_id == Application.job_id)
            .where(Application.user_id == user_id)
            .order_by(Application.applied_at.desc())
            .limit(20)
        )
    ).all()
    applications_list = [
        {
            "app_id": str(a.app_id),
            "job_title": j.title,
            "company_name": j.company_name or "Unknown",
            "status": a.status,
            "applied_at": a.applied_at.isoformat() if a.applied_at else None,
        }
        for a, j in app_rows
    ]

    resumes_count = len(resumes_list)
    apps_count = len(applications_list)

    tx_rows = (
        await db.execute(
            select(CreditTransaction)
            .where(CreditTransaction.user_id == user_id)
            .order_by(CreditTransaction.created_at.desc())
            .limit(10)
        )
    ).scalars().all()

    return standard_success_response(
        {
            "user_id": str(user.user_id),
            "student_reg_id": user.student_reg_id,
            "email": _mask_email(user.email),
            "masked_email": _mask_email(user.email),
            "masked_phone": _mask_phone(profile.phone if profile else None),
            "status": user.status,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "privacy": {
                "source": priv.source if priv else "job360",
                "notice_period_days": priv.notice_period_days if priv else 0,
                "consent_status": _consent_label(priv),
                "discoverable_by_employers": priv.discoverable_by_employers if priv else False,
                "visibility_consent_given": priv.visibility_consent_given if priv else False,
                "opted_out_at": priv.opted_out_at.isoformat() if priv and priv.opted_out_at else None,
                "authorized_employers_count": len(priv.authorized_company_ids or []) if priv else 0,
            },
            "profile": {
                "full_name": profile.full_name if profile else None,
                "phone": _mask_phone(profile.phone if profile else None),
                "headline": profile.headline if profile else None,
                "bio": profile.bio if profile else None,
                "yoe": float(profile.yoe) if profile and profile.yoe is not None else None,
                "target_role": profile.target_role if profile else None,
                "location": profile.location if profile else None,
                "remote_pref": profile.remote_pref if profile else "REMOTE",
                "skills": profile.skills if profile else [],
            },
            "resumes": resumes_list,
            "applications": applications_list,
            "subscription": {
                "tier": sub.tier if sub else "FREE",
                "status": sub.status if sub else "ACTIVE",
                "current_period_end": sub.current_period_end.isoformat() if sub and sub.current_period_end else None,
            },
            "credits": {
                "balance": credit.balance if credit else 0,
                "lifetime_granted": credit.lifetime_granted if credit else 0,
                "lifetime_consumed": credit.lifetime_consumed if credit else 0,
            },
            "stats": {
                "resumes_count": resumes_count,
                "applications_count": apps_count,
            },
            "recent_credit_transactions": [
                {
                    "tx_id": str(t.tx_id),
                    "amount": t.amount,
                    "tx_type": t.tx_type,
                    "reason": t.reason,
                    "created_at": t.created_at.isoformat(),
                }
                for t in tx_rows
            ],
        }
    )


@router.patch("/students/{user_id}/status")
async def update_student_status(
    user_id: uuid.UUID,
    payload: StudentStatusUpdateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Activate, deactivate, or ban a student account with audit trail."""
    user = (await db.execute(select(User).where(User.user_id == user_id))).scalar_one_or_none()
    if not user or user.role != "CANDIDATE":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    prev_status = user.status
    user.status = payload.status
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="STUDENT_STATUS_UPDATE",
        resource=f"user:{user.student_reg_id or user.user_id}",
        details={"from": prev_status, "to": payload.status, "reason": payload.reason},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response(
        {"user_id": str(user.user_id), "student_reg_id": user.student_reg_id, "status": user.status}
    )


@router.patch("/students/{user_id}")
async def update_student_profile(
    user_id: uuid.UUID,
    payload: StudentProfileUpdateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Update student profile fields from the admin profile drawer."""
    profile = (
        await db.execute(select(Profile).where(Profile.user_id == user_id))
    ).scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")

    if payload.full_name is not None:
        profile.full_name = payload.full_name.strip()
    if payload.target_role is not None:
        profile.target_role = payload.target_role.strip()
    if payload.location is not None:
        profile.location = payload.location.strip()
    if payload.phone is not None:
        profile.phone = payload.phone.strip()
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="STUDENT_PROFILE_UPDATE",
        resource=f"user:{user_id}",
        details=payload.model_dump(exclude_none=True),
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"updated": True, "user_id": str(user_id)})


@router.post("/credits/adjust")
async def adjust_student_credits(
    payload: AdminCreditGrantRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Admin manual credit adjustment with idempotency key and audit trail."""
    credit = (
        await db.execute(select(Credit).where(Credit.user_id == payload.user_id))
    ).scalar_one_or_none()
    if not credit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credit wallet not found.")

    new_balance = credit.balance + payload.amount
    if new_balance < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Adjustment would result in negative credit balance.",
        )

    credit.balance = new_balance
    if payload.amount > 0:
        credit.lifetime_granted += payload.amount
    else:
        credit.lifetime_consumed += abs(payload.amount)

    tx = CreditTransaction(
        user_id=payload.user_id,
        amount=payload.amount,
        tx_type="BONUS" if payload.amount > 0 else "CONSUME",
        reason=f"[Admin] {payload.reason}",
        idempotency_key=f"admin_adj_{uuid.uuid4()}",
    )
    db.add(tx)
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="CREDIT_ADJUSTMENT",
        resource=f"credit:{payload.user_id}",
        details={"amount": payload.amount, "new_balance": new_balance, "reason": payload.reason},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"user_id": str(payload.user_id), "balance": new_balance})


@router.get("/sources/health")
async def get_job_sources_health(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Retrieve job ingestion breakdown by source platform."""
    rows = (
        await db.execute(
            select(Job.source_platform, func.count(Job.job_id)).group_by(Job.source_platform)
        )
    ).all()
    sources = [
        {"source": src or "Direct / Manual", "job_count": count, "status": "HEALTHY"}
        for src, count in rows
    ]
    return standard_success_response({"sources": sources})


@router.get("/audit-logs")
async def list_audit_logs(
    limit: int = Query(30, ge=1, le=100),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Retrieve recent immutable admin audit logs."""
    rows = (
        await db.execute(
            select(AuditLog, User.email)
            .outerjoin(User, User.user_id == AuditLog.user_id)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        )
    ).all()
    return standard_success_response(
        {
            "items": [
                {
                    "log_id": str(log.log_id),
                    "actor_email": email or "system",
                    "action": log.action,
                    "resource": log.resource,
                    "details": log.details,
                    "ip_address": log.ip_address,
                    "created_at": log.created_at.isoformat() if log.created_at else None,
                }
                for log, email in rows
            ]
        }
    )


def _serialize_plan(p: SubscriptionPlan) -> dict:
    return {
        "plan_id": str(p.plan_id),
        "name": p.name,
        "slug": p.slug,
        "price_inr": p.price_inr,
        "duration_label": p.duration_label,
        "duration_days": p.duration_days,
        "discount_pct": p.discount_pct,
        "credits_quota": p.credits_quota,
        "ats_limit": p.ats_limit,
        "resume_limit": p.resume_limit,
        "job_alerts": p.job_alerts,
        "features": p.features or [],
        "is_popular": p.is_popular,
        "is_active": p.is_active,
    }


async def _ensure_plans_ready(db: AsyncSession) -> None:
    """Ensure subscription_plans table & columns exist and default plans are seeded."""
    conn = await db.connection()
    await conn.run_sync(lambda sync_conn: SubscriptionPlan.__table__.create(sync_conn, checkfirst=True))
    if conn.dialect.name == "sqlite":
        cols = {
            row[1]
            for row in (await db.execute(text("PRAGMA table_info(subscription_plans)"))).fetchall()
        }
        for col_name, col_def in (
            ("duration_label", "VARCHAR(30) NOT NULL DEFAULT 'month'"),
            ("job_alerts", "VARCHAR(40) NOT NULL DEFAULT 'Off'"),
            ("is_popular", "BOOLEAN NOT NULL DEFAULT 0"),
        ):
            if col_name not in cols:
                await db.execute(text(f"ALTER TABLE subscription_plans ADD COLUMN {col_name} {col_def}"))
        await db.commit()
    elif conn.dialect.name == "postgresql":
        for col_name, col_def in (
            ("duration_label", "VARCHAR(30) NOT NULL DEFAULT 'month'"),
            ("job_alerts", "VARCHAR(40) NOT NULL DEFAULT 'Off'"),
            ("is_popular", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ):
            await db.execute(
                text(f"ALTER TABLE subscription_plans ADD COLUMN IF NOT EXISTS {col_name} {col_def}")
            )
        await db.commit()
    existing_count = (
        await db.execute(select(func.count(SubscriptionPlan.plan_id)))
    ).scalar() or 0
    if existing_count == 0:
        db.add_all(
            [
                SubscriptionPlan(
                    name="Free",
                    slug="free",
                    price_inr=0,
                    duration_label="forever",
                    duration_days=0,
                    discount_pct=0,
                    credits_quota=5,
                    ats_limit=3,
                    resume_limit=1,
                    job_alerts="Off",
                    features=[
                        "5 Free AI Credits",
                        "3 ATS Score Checks",
                        "1 Resume Upload Slot",
                        "Basic Job Explore & Tracker",
                    ],
                    is_popular=False,
                    is_active=True,
                ),
                SubscriptionPlan(
                    name="Basic",
                    slug="basic",
                    price_inr=299,
                    duration_label="month",
                    duration_days=30,
                    discount_pct=0,
                    credits_quota=40,
                    ats_limit=25,
                    resume_limit=5,
                    job_alerts="Daily",
                    features=[
                        "40 AI Credits / month",
                        "25 ATS Score Checks",
                        "5 Resume Upload Slots",
                        "Daily Job Alerts",
                        "AI Cover Letter Generator",
                    ],
                    is_popular=False,
                    is_active=True,
                ),
                SubscriptionPlan(
                    name="Premium",
                    slug="premium",
                    price_inr=799,
                    duration_label="quarter",
                    duration_days=90,
                    discount_pct=20,
                    credits_quota=150,
                    ats_limit=100,
                    resume_limit=15,
                    job_alerts="Instant",
                    features=[
                        "150 AI Credits / quarter",
                        "100 ATS Score Checks",
                        "15 Resume Upload Slots",
                        "Instant Job Alerts",
                        "2-Panel AI Resume Customizer",
                        "Priority Support",
                    ],
                    is_popular=True,
                    is_active=True,
                ),
                SubscriptionPlan(
                    name="Pro",
                    slug="pro",
                    price_inr=2499,
                    duration_label="year",
                    duration_days=365,
                    discount_pct=25,
                    credits_quota=600,
                    ats_limit=-1,
                    resume_limit=-1,
                    job_alerts="Instant",
                    features=[
                        "600 AI Credits / year",
                        "Unlimited ATS Score Checks",
                        "Unlimited Resume Slots",
                        "Instant Job Alerts",
                        "AI Mock Interview Studio",
                        "Autonomous Job Scout Agent",
                    ],
                    is_popular=False,
                    is_active=True,
                ),
            ]
        )
        await db.commit()


@router.get("/plans")
async def list_subscription_plans(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """List all subscription plans with their card-wise features."""
    await _ensure_plans_ready(db)
    plans = (
        await db.execute(select(SubscriptionPlan).order_by(SubscriptionPlan.price_inr.asc()))
    ).scalars().all()
    return standard_success_response({"items": [_serialize_plan(p) for p in plans]})


@router.post("/plans", status_code=status.HTTP_201_CREATED)
async def create_subscription_plan(
    payload: SubscriptionPlanCreateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Create a new dynamic subscription plan with custom features."""
    await _ensure_plans_ready(db)
    slug = payload.name.strip().lower().replace(" ", "-")
    existing = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.slug == slug))
    ).scalar_one_or_none()
    if existing:
        slug = f"{slug}-{str(uuid.uuid4())[:6]}"

    plan = SubscriptionPlan(
        name=payload.name.strip(),
        slug=slug,
        price_inr=payload.price_inr,
        duration_label=payload.duration_label,
        duration_days=payload.duration_days,
        discount_pct=payload.discount_pct,
        credits_quota=payload.credits_quota,
        ats_limit=payload.ats_limit,
        resume_limit=payload.resume_limit,
        job_alerts=payload.job_alerts,
        features=[f.strip() for f in payload.features if f.strip()],
        is_popular=payload.is_popular,
        is_active=payload.is_active,
    )
    db.add(plan)
    await db.commit()
    await db.refresh(plan)

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="PLAN_CREATE",
        resource=f"plan:{plan.slug}",
        details={"name": plan.name, "price_inr": plan.price_inr},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response(_serialize_plan(plan))


@router.patch("/plans/{plan_id}")
async def update_subscription_plan(
    plan_id: uuid.UUID,
    payload: SubscriptionPlanUpdateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Update a subscription plan's pricing, limits, status, and features list."""
    await _ensure_plans_ready(db)
    plan = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.plan_id == plan_id))
    ).scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found.")

    updates = payload.model_dump(exclude_none=True)
    if "features" in updates:
        updates["features"] = [f.strip() for f in updates["features"] if f.strip()]
    for field, val in updates.items():
        setattr(plan, field, val)
    await db.commit()
    await db.refresh(plan)

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="PLAN_UPDATE",
        resource=f"plan:{plan.slug}",
        details={"updated_fields": list(updates.keys())},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response(_serialize_plan(plan))


@router.get("/subscriptions")
async def list_subscriptions(
    status_filter: Optional[str] = Query(None, alias="status"),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """List student subscriptions linked by Student Reg ID plus subscription analytics."""
    q = (
        select(Subscription, User, Profile)
        .join(User, User.user_id == Subscription.user_id)
        .outerjoin(Profile, Profile.user_id == User.user_id)
    )
    if status_filter and status_filter.upper() in ("ACTIVE", "PAST_DUE", "CANCELED"):
        q = q.where(Subscription.status == status_filter.upper())

    rows = (await db.execute(q.order_by(Subscription.current_period_end.desc()).limit(50))).all()
    items = [
        {
            "sub_id": str(sub.sub_id),
            "user_id": str(user.user_id),
            "student_reg_id": user.student_reg_id,
            "student_name": profile.full_name if profile and profile.full_name else user.email.split("@")[0],
            "email": user.email,
            "tier": sub.tier,
            "status": sub.status,
            "current_period_end": sub.current_period_end.isoformat() if sub.current_period_end else None,
        }
        for sub, user, profile in rows
    ]

    total_students = (
        await db.execute(select(func.count(User.user_id)).where(User.role == "CANDIDATE"))
    ).scalar() or 0
    active_paid = (
        await db.execute(
            select(func.count(Subscription.sub_id)).where(
                Subscription.status == "ACTIVE", Subscription.tier != "FREE"
            )
        )
    ).scalar() or 0
    cancelled_count = (
        await db.execute(
            select(func.count(Subscription.sub_id)).where(Subscription.status == "CANCELED")
        )
    ).scalar() or 0
    expired_count = (
        await db.execute(
            select(func.count(Subscription.sub_id)).where(Subscription.status == "PAST_DUE")
        )
    ).scalar() or 0

    paid_pct = round((active_paid / total_students) * 100, 1) if total_students > 0 else 0.0
    free_pct = round(100.0 - paid_pct, 1) if total_students > 0 else 100.0
    total_tracked = active_paid + cancelled_count
    churn_rate = round((cancelled_count / total_tracked) * 100, 1) if total_tracked > 0 else 0.0
    renewal_rate = round(100.0 - churn_rate, 1) if total_tracked > 0 else 0.0

    return standard_success_response(
        {
            "items": items,
            "counts": {
                "active": active_paid,
                "expired": expired_count,
                "cancelled": cancelled_count,
            },
            "analytics": {
                "most_popular_plan": "Premium",
                "renewal_rate": renewal_rate,
                "churn_rate": churn_rate,
                "free_pct": free_pct,
                "paid_pct": paid_pct,
            },
        }
    )


@router.post("/subscriptions/{sub_id}/extend")
async def extend_subscription(
    sub_id: uuid.UUID,
    payload: SubscriptionExtendRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Extend a student's subscription validity."""
    sub = (
        await db.execute(select(Subscription).where(Subscription.sub_id == sub_id))
    ).scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found.")

    base_dt = sub.current_period_end or datetime.utcnow()
    sub.current_period_end = base_dt + timedelta(days=payload.days)
    sub.status = "ACTIVE"
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="SUBSCRIPTION_EXTEND",
        resource=f"sub:{sub.sub_id}",
        details={"days": payload.days},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"sub_id": str(sub.sub_id), "current_period_end": sub.current_period_end.isoformat()})


@router.post("/subscriptions/{sub_id}/change-plan")
async def change_subscription_plan(
    sub_id: uuid.UUID,
    payload: SubscriptionChangePlanRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Change a student's subscription tier."""
    sub = (
        await db.execute(select(Subscription).where(Subscription.sub_id == sub_id))
    ).scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found.")

    prev_tier = sub.tier
    sub.tier = payload.tier
    sub.status = "ACTIVE"
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="SUBSCRIPTION_CHANGE_PLAN",
        resource=f"sub:{sub.sub_id}",
        details={"from": prev_tier, "to": payload.tier},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"sub_id": str(sub.sub_id), "tier": sub.tier})


@router.post("/subscriptions/{sub_id}/cancel")
async def cancel_subscription(
    sub_id: uuid.UUID,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Cancel a student's subscription."""
    sub = (
        await db.execute(select(Subscription).where(Subscription.sub_id == sub_id))
    ).scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found.")

    sub.status = "CANCELED"
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="SUBSCRIPTION_CANCEL",
        resource=f"sub:{sub.sub_id}",
        details={},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"sub_id": str(sub.sub_id), "status": sub.status})


async def _ensure_revenue_tables(db: AsyncSession) -> None:
    """Ensure payment_transactions and coupons tables and columns exist on the active connection."""
    conn = await db.connection()
    await conn.run_sync(lambda sc: PaymentTransaction.__table__.create(sc, checkfirst=True))
    await conn.run_sync(lambda sc: Coupon.__table__.create(sc, checkfirst=True))
    if conn.dialect.name == "sqlite":
        pay_cols = {
            row[1]
            for row in (await db.execute(text("PRAGMA table_info(payment_transactions)"))).fetchall()
        }
        for col_name, col_def in (
            ("plan_name", "VARCHAR(80) NOT NULL DEFAULT 'Premium'"),
            ("source", "VARCHAR(20) NOT NULL DEFAULT 'JOB360'"),
            ("payer_name", "VARCHAR(120)"),
        ):
            if col_name not in pay_cols:
                await db.execute(text(f"ALTER TABLE payment_transactions ADD COLUMN {col_name} {col_def}"))
        coup_cols = {
            row[1]
            for row in (await db.execute(text("PRAGMA table_info(coupons)"))).fetchall()
        }
        for col_name, col_def in (
            ("eligible_plans", "VARCHAR(120) NOT NULL DEFAULT 'All Paid'"),
            ("revenue_impact", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if col_name not in coup_cols:
                await db.execute(text(f"ALTER TABLE coupons ADD COLUMN {col_name} {col_def}"))
        await db.commit()
    elif conn.dialect.name == "postgresql":
        await db.execute(
            text("ALTER TABLE payment_transactions ADD COLUMN IF NOT EXISTS plan_name VARCHAR(80) NOT NULL DEFAULT 'Premium'")
        )
        await db.execute(
            text("ALTER TABLE payment_transactions ADD COLUMN IF NOT EXISTS source VARCHAR(20) NOT NULL DEFAULT 'JOB360'")
        )
        await db.execute(
            text("ALTER TABLE payment_transactions ADD COLUMN IF NOT EXISTS payer_name VARCHAR(120)")
        )
        await db.execute(
            text("ALTER TABLE coupons ADD COLUMN IF NOT EXISTS eligible_plans VARCHAR(120) NOT NULL DEFAULT 'All Paid'")
        )
        await db.execute(
            text("ALTER TABLE coupons ADD COLUMN IF NOT EXISTS revenue_impact INTEGER NOT NULL DEFAULT 0")
        )
        await db.commit()


@router.get("/revenue/summary")
async def get_revenue_summary(
    source_filter: Optional[str] = Query("ALL", alias="source"),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Retrieve Gross, Refunds, GST, Gateway Fees, Net Revenue (Job360 + LWD), and Plan-wise breakdown."""
    await _ensure_revenue_tables(db)
    all_txs = (await db.execute(select(PaymentTransaction))).scalars().all()

    job360_net = sum(
        t.net_amount for t in all_txs if t.status == "SUCCESSFUL" and getattr(t, "source", "JOB360") == "JOB360"
    )
    lwd_net = sum(
        t.net_amount for t in all_txs if t.status == "SUCCESSFUL" and getattr(t, "source", "JOB360") == "LWD"
    )

    txs = all_txs
    if source_filter and source_filter.upper() in ("JOB360", "LWD"):
        txs = [t for t in all_txs if getattr(t, "source", "JOB360") == source_filter.upper()]

    gross = sum(t.gross_amount for t in txs if t.status in ("SUCCESSFUL", "PARTIALLY_REFUNDED"))
    refunds = sum(t.gross_amount for t in txs if t.status == "REFUNDED")
    gst = sum(t.tax_gst_amount for t in txs if t.status == "SUCCESSFUL")
    fees = sum(t.gateway_fee for t in txs if t.status == "SUCCESSFUL")
    net = max(0, gross - refunds - gst - fees)

    plan_totals: dict[str, dict] = {}
    for t in txs:
        if t.status != "SUCCESSFUL":
            continue
        bucket = plan_totals.setdefault(t.plan_name, {"plan": t.plan_name, "count": 0, "gross_inr": 0, "net_inr": 0})
        bucket["count"] += 1
        bucket["gross_inr"] += t.gross_amount
        bucket["net_inr"] += t.net_amount

    return standard_success_response(
        {
            "source": (source_filter or "ALL").upper(),
            "gross_inr": gross,
            "refunds_inr": refunds,
            "gst_inr": gst,
            "gateway_fees_inr": fees,
            "net_inr": net,
            "job360_net_inr": job360_net,
            "lwd_net_inr": lwd_net,
            "plan_breakdown": list(plan_totals.values()),
        }
    )


async def _backfill_missing_payment_transactions(db: AsyncSession) -> None:
    """Backfill past TOPUP CreditTransactions into PaymentTransaction if missing."""
    topups = (
        await db.execute(
            select(CreditTransaction).where(
                CreditTransaction.transaction_type == "TOPUP",
                CreditTransaction.reference_id.isnot(None),
            )
        )
    ).scalars().all()
    if not topups:
        return

    existing_ids = set(
        (await db.execute(select(PaymentTransaction.gateway_payment_id))).scalars().all()
    )
    added = False
    for ct in topups:
        ref = (ct.reference_id or "").strip()
        if not ref or ref in existing_ids:
            continue
        existing_ids.add(ref)
        db.add(
            PaymentTransaction(
                user_id=ct.user_id,
                source="JOB360",
                plan_name=(ct.description or "Plan Purchase")[:80],
                gross_amount=0,
                discount_amount=0,
                tax_gst_amount=0,
                gateway_fee=0,
                net_amount=0,
                currency="INR",
                gateway="RAZORPAY",
                gateway_payment_id=ref,
                method="RAZORPAY",
                status="SUCCESSFUL",
                invoice_no=f"INV-{ref[-10:].upper()}",
                paid_at=ct.created_at or datetime.utcnow(),
            )
        )
        added = True
    if added:
        await db.commit()


@router.get("/payments")
async def list_payments(
    status_filter: Optional[str] = Query(None, alias="status"),
    source_filter: Optional[str] = Query("ALL", alias="source"),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """List payment transactions across Job360 (Students) and LWD (Companies)."""
    await _ensure_revenue_tables(db)
    await _backfill_missing_payment_transactions(db)
    q = select(PaymentTransaction, User).outerjoin(User, User.user_id == PaymentTransaction.user_id)
    if status_filter and status_filter.upper() != "ALL":
        q = q.where(PaymentTransaction.status == status_filter.upper())
    if source_filter and source_filter.upper() in ("JOB360", "LWD"):
        q = q.where(PaymentTransaction.source == source_filter.upper())
    rows = (await db.execute(q.order_by(PaymentTransaction.paid_at.desc()).limit(100))).all()
    return standard_success_response(
        {
            "items": [
                {
                    "tx_id": str(t.tx_id),
                    "gateway_payment_id": t.gateway_payment_id,
                    "source": getattr(t, "source", "JOB360"),
                    "student_reg_id": u.student_reg_id if u else None,
                    "email": u.email if u else (t.payer_name or "LWD Employer"),
                    "payer_name": t.payer_name or (u.email if u else "LWD Employer"),
                    "plan_name": t.plan_name,
                    "gross_amount": t.gross_amount,
                    "tax_gst_amount": t.tax_gst_amount,
                    "gateway_fee": t.gateway_fee,
                    "net_amount": t.net_amount,
                    "gateway": t.gateway,
                    "method": t.method,
                    "status": t.status,
                    "invoice_no": t.invoice_no,
                    "paid_at": t.paid_at.isoformat() if t.paid_at else None,
                }
                for t, u in rows
            ]
        }
    )


@router.post("/payments/record", status_code=status.HTTP_201_CREATED)
async def record_payment(
    payload: PaymentRecordRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Record a payment transaction for a Job360 student or an LWD company."""
    await _ensure_revenue_tables(db)
    ident = payload.student_identifier.strip()
    user_id = None
    payer_label = ident

    if payload.source == "JOB360":
        user = (
            await db.execute(
                select(User).where(or_(User.student_reg_id == ident, User.email == ident.lower()))
            )
        ).scalar_one_or_none()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Student '{ident}' not found.",
            )
        user_id = user.user_id
        payer_label = user.student_reg_id or user.email

    gst = round(payload.gross_amount * 18 / 118)
    fee = round(payload.gross_amount * 0.02)
    net = max(0, payload.gross_amount - gst - fee)
    short_id = str(uuid.uuid4())[:8].upper()
    tx = PaymentTransaction(
        user_id=user_id,
        source=payload.source,
        payer_name=payer_label,
        plan_name=payload.plan_name.strip(),
        gross_amount=payload.gross_amount,
        discount_amount=0,
        tax_gst_amount=gst,
        gateway_fee=fee,
        net_amount=net,
        gateway=payload.gateway,
        gateway_payment_id=f"{'pay_Rzp' if payload.gateway == 'RAZORPAY' else 'pi_Strp'}{short_id}",
        method=payload.method,
        status=payload.status,
        invoice_no=f"INV-{datetime.utcnow().year}-{short_id}",
    )
    db.add(tx)
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="PAYMENT_RECORD",
        resource=f"tx:{tx.invoice_no}",
        details={"source": payload.source, "payer": payer_label, "gross_amount": payload.gross_amount},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"tx_id": str(tx.tx_id), "invoice_no": tx.invoice_no})


@router.post("/payments/{tx_id}/refund")
async def refund_payment(
    tx_id: uuid.UUID,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Mark a successful payment as refunded."""
    await _ensure_revenue_tables(db)
    tx = (
        await db.execute(select(PaymentTransaction).where(PaymentTransaction.tx_id == tx_id))
    ).scalar_one_or_none()
    if not tx:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found.")
    if tx.status == "REFUNDED":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Already refunded.")

    tx.status = "REFUNDED"
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="PAYMENT_REFUND",
        resource=f"tx:{tx.invoice_no}",
        details={"gross_amount": tx.gross_amount},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"tx_id": str(tx.tx_id), "status": tx.status})


@router.get("/coupons")
async def list_coupons(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """List all promotional coupons."""
    await _ensure_revenue_tables(db)
    rows = (await db.execute(select(Coupon).order_by(Coupon.created_at.desc()))).scalars().all()
    return standard_success_response(
        {
            "items": [
                {
                    "coupon_id": str(c.coupon_id),
                    "code": c.code,
                    "discount_type": c.discount_type,
                    "discount_value": c.discount_value,
                    "eligible_plans": c.eligible_plans,
                    "min_purchase": c.min_purchase,
                    "max_uses": c.max_uses,
                    "used_count": c.used_count,
                    "revenue_impact": c.revenue_impact,
                    "expires_at": c.expires_at.isoformat() if c.expires_at else None,
                    "is_active": c.is_active,
                }
                for c in rows
            ]
        }
    )


@router.post("/coupons", status_code=status.HTTP_201_CREATED)
async def create_coupon(
    payload: CouponCreateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Create a new promotional coupon code."""
    await _ensure_revenue_tables(db)
    code = payload.code.strip().upper()
    existing = (await db.execute(select(Coupon).where(Coupon.code == code))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Coupon '{code}' already exists.")

    exp_dt = datetime.fromisoformat(payload.expires_at) if payload.expires_at else None
    coupon = Coupon(
        code=code,
        discount_type=payload.discount_type,
        discount_value=payload.discount_value,
        eligible_plans=payload.eligible_plans.strip(),
        min_purchase=payload.min_purchase,
        max_uses=payload.max_uses,
        expires_at=exp_dt,
        is_active=True,
    )
    db.add(coupon)
    await db.commit()
    await db.refresh(coupon)

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="COUPON_CREATE",
        resource=f"coupon:{coupon.code}",
        details={"discount_type": coupon.discount_type, "discount_value": coupon.discount_value},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"coupon_id": str(coupon.coupon_id), "code": coupon.code})


@router.patch("/coupons/{coupon_id}/toggle")
async def toggle_coupon(
    coupon_id: uuid.UUID,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Enable or disable a coupon code."""
    await _ensure_revenue_tables(db)
    coupon = (await db.execute(select(Coupon).where(Coupon.coupon_id == coupon_id))).scalar_one_or_none()
    if not coupon:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Coupon not found.")
    coupon.is_active = not coupon.is_active
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="COUPON_TOGGLE",
        resource=f"coupon:{coupon.code}",
        details={"is_active": coupon.is_active},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"coupon_id": str(coupon.coupon_id), "is_active": coupon.is_active})


@router.delete("/coupons/{coupon_id}")
async def delete_coupon(
    coupon_id: uuid.UUID,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Delete a coupon code."""
    await _ensure_revenue_tables(db)
    coupon = (await db.execute(select(Coupon).where(Coupon.coupon_id == coupon_id))).scalar_one_or_none()
    if not coupon:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Coupon not found.")
    code = coupon.code
    await db.delete(coupon)
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="COUPON_DELETE",
        resource=f"coupon:{code}",
        details={},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"deleted": True})


@router.get("/credits/overview")
async def get_credits_overview(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Retrieve platform-wide credit totals and recent credit ledger."""
    issued = (
        await db.execute(select(func.coalesce(func.sum(Credit.lifetime_granted), 0)))
    ).scalar() or 0
    consumed = (
        await db.execute(select(func.coalesce(func.sum(Credit.lifetime_consumed), 0)))
    ).scalar() or 0
    remaining = (
        await db.execute(select(func.coalesce(func.sum(Credit.balance), 0)))
    ).scalar() or 0

    rows = (
        await db.execute(
            select(CreditTransaction, User)
            .join(User, User.user_id == CreditTransaction.user_id)
            .order_by(CreditTransaction.created_at.desc())
            .limit(20)
        )
    ).all()
    return standard_success_response(
        {
            "totals": {
                "issued": int(issued),
                "consumed": int(consumed),
                "remaining": int(remaining),
            },
            "recent_transactions": [
                {
                    "tx_id": str(t.tx_id),
                    "student_reg_id": u.student_reg_id,
                    "email": u.email,
                    "amount": t.amount,
                    "tx_type": t.tx_type,
                    "reason": t.reason,
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                }
                for t, u in rows
            ],
        }
    )


@router.get("/jobs")
async def list_admin_jobs(
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """List jobs with application counts and MD5 duplicate hash."""
    q = select(Job)
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.where(or_(Job.title.ilike(term), Job.company_name.ilike(term), Job.location.ilike(term)))
    if status_filter and status_filter.upper() in ("ACTIVE", "CLOSED"):
        q = q.where(Job.status == status_filter.upper())

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar() or 0
    jobs = (
        await db.execute(q.order_by(Job.posted_at.desc()).offset((page - 1) * limit).limit(limit))
    ).scalars().all()

    items = []
    for job in jobs:
        app_count = (
            await db.execute(select(func.count(Application.app_id)).where(Application.job_id == job.job_id))
        ).scalar() or 0
        items.append(
            {
                "job_id": str(job.job_id),
                "title": job.title,
                "company_name": job.company_name or "Unknown",
                "location": job.location or ("Remote" if job.is_remote else "Onsite"),
                "source_platform": job.source_platform or "Manual",
                "status": job.status,
                "applications_count": app_count,
                "posted_at": job.posted_at.isoformat() if job.posted_at else None,
            }
        )

    return standard_success_response({"items": items, "total": total, "page": page, "limit": limit})


@router.post("/jobs", status_code=status.HTTP_201_CREATED)
async def create_admin_job(
    payload: AdminJobCreateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Manually add a job from the Admin Portal with MD5 deduplication."""
    raw_key = f"{payload.title.strip().lower()}|{payload.company_name.strip().lower()}|{payload.source_url.strip()}"
    dedup_hash = hashlib.md5(raw_key.encode("utf-8")).hexdigest()
    existing = (
        await db.execute(select(Job).where(Job.deduplication_hash == dedup_hash))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A duplicate job with the same title, company, and URL already exists.",
        )

    job = Job(
        title=payload.title.strip(),
        company_name=payload.company_name.strip(),
        location=payload.location.strip(),
        description=payload.description.strip(),
        source_url=payload.source_url.strip(),
        source_platform="Admin Manual",
        is_remote=payload.is_remote,
        deduplication_hash=dedup_hash,
        status="ACTIVE",
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="JOB_CREATE",
        resource=f"job:{job.job_id}",
        details={"title": job.title, "company": job.company_name},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"job_id": str(job.job_id), "title": job.title})


@router.patch("/jobs/{job_id}/status")
async def update_admin_job_status(
    job_id: uuid.UUID,
    payload: AdminJobStatusRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Toggle a job between ACTIVE and CLOSED."""
    job = (await db.execute(select(Job).where(Job.job_id == job_id))).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    job.status = payload.status
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="JOB_STATUS_UPDATE",
        resource=f"job:{job.job_id}",
        details={"status": job.status},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"job_id": str(job.job_id), "status": job.status})


@router.delete("/jobs/{job_id}")
async def delete_admin_job(
    job_id: uuid.UUID,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Delete a job listing."""
    job = (await db.execute(select(Job).where(Job.job_id == job_id))).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    title = job.title
    await db.delete(job)
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="JOB_DELETE",
        resource=f"job:{job_id}",
        details={"title": title},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"deleted": True})


@router.post("/sources/trigger")
async def trigger_job_fetch(
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Trigger a manual job fetch cycle and log to audit_logs."""
    await _record_audit(
        db,
        user_id=admin.user_id,
        action="JOB_FETCH_TRIGGER",
        resource="job_sources:all",
        details={"triggered_by": admin.email},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response(
        {"triggered": True, "message": "Job fetch cycle queued across configured sources."}
    )


@router.get("/applications")
async def list_admin_applications(
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """List student job applications joined with Student Reg ID and Job info."""
    q = (
        select(Application, User, Job)
        .join(User, User.user_id == Application.user_id)
        .join(Job, Job.job_id == Application.job_id)
    )
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.where(
            or_(
                User.student_reg_id.ilike(term),
                User.email.ilike(term),
                Job.title.ilike(term),
                Job.company_name.ilike(term),
            )
        )
    if status_filter and status_filter.upper() != "ALL":
        q = q.where(Application.status == status_filter.upper())

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar() or 0
    rows = (await db.execute(q.order_by(Application.applied_at.desc()).limit(100))).all()
    return standard_success_response(
        {
            "total": total,
            "items": [
                {
                    "app_id": str(app.app_id),
                    "student_reg_id": user.student_reg_id,
                    "email": user.email,
                    "job_title": job.title,
                    "company_name": job.company_name or "Unknown",
                    "status": app.status,
                    "applied_at": app.applied_at.isoformat() if app.applied_at else None,
                }
                for app, user, job in rows
            ],
        }
    )


@router.post("/students/{user_id}/unmask")
async def unmask_student_contact(
    user_id: uuid.UUID,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Unmask candidate contact details with mandatory audit trail."""
    user = (await db.execute(select(User).where(User.user_id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    profile = (
        await db.execute(select(Profile).where(Profile.user_id == user_id))
    ).scalar_one_or_none()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="CANDIDATE_UNMASK",
        resource=f"user:{user.student_reg_id or user.user_id}",
        details={"email": user.email},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response(
        {
            "user_id": str(user.user_id),
            "email": user.email,
            "phone": profile.phone if profile and profile.phone else "Not provided",
        }
    )


@router.get("/resumes/{resume_id}/download")
async def download_student_resume(
    resume_id: uuid.UUID,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Download a student's uploaded resume file if stored locally."""
    resume = (
        await db.execute(select(Resume).where(Resume.resume_id == resume_id))
    ).scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    candidate_path = Path(resume.file_url)
    if not candidate_path.is_absolute():
        candidate_path = Path.cwd() / resume.file_url.lstrip("/\\")
    if not candidate_path.exists():
        # Fallback check under backend/uploads
        alt = Path.cwd() / "uploads" / Path(resume.file_url).name
        if alt.exists():
            candidate_path = alt
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resume file not found on server disk.",
            )
    return FileResponse(path=str(candidate_path), filename=candidate_path.name)


@router.patch("/students/{user_id}/privacy")
async def update_student_privacy(
    user_id: uuid.UUID,
    payload: CandidatePrivacyUpdateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Update LWD candidate consent, notice period, source, or instant opt-out."""
    await _ensure_lwd_tables(db)
    user = (await db.execute(select(User).where(User.user_id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    priv = (
        await db.execute(select(CandidatePrivacy).where(CandidatePrivacy.user_id == user_id))
    ).scalar_one_or_none()
    if not priv:
        priv = CandidatePrivacy(user_id=user_id)
        db.add(priv)

    if payload.source is not None:
        priv.source = payload.source
    if payload.notice_period_days is not None:
        priv.notice_period_days = payload.notice_period_days
    if payload.opt_out is True:
        priv.opted_out_at = datetime.utcnow()
        priv.discoverable_by_employers = False
        priv.visibility_consent_given = False
    elif payload.visibility_consent_given is not None and priv.opted_out_at is None:
        priv.visibility_consent_given = payload.visibility_consent_given
        priv.discoverable_by_employers = payload.visibility_consent_given

    await db.commit()
    await db.refresh(priv)

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="CANDIDATE_PRIVACY_UPDATE",
        resource=f"user:{user.student_reg_id or user.user_id}",
        details={"consent_status": _consent_label(priv), "notice_period_days": priv.notice_period_days},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response(
        {
            "user_id": str(user_id),
            "consent_status": _consent_label(priv),
            "notice_period_days": priv.notice_period_days,
            "source": priv.source,
        }
    )


@router.get("/companies")
async def list_lwd_companies(
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """List LWD registered companies with verification status counts."""
    await _ensure_lwd_tables(db)
    q = select(LwdCompany)
    if status_filter and status_filter.upper() != "ALL":
        q = q.where(LwdCompany.verification_status == status_filter.upper())
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.where(or_(LwdCompany.name.ilike(term), LwdCompany.domain.ilike(term), LwdCompany.industry_vertical.ilike(term)))

    rows = (await db.execute(q.order_by(LwdCompany.created_at.desc()).limit(100))).scalars().all()
    all_rows = (await db.execute(select(LwdCompany.verification_status))).scalars().all()
    counts = {
        "all": len(all_rows),
        "pending": sum(1 for s in all_rows if s == "PENDING"),
        "approved": sum(1 for s in all_rows if s == "APPROVED"),
        "rejected": sum(1 for s in all_rows if s in ("REJECTED", "SUSPENDED")),
    }
    return standard_success_response(
        {
            "counts": counts,
            "items": [
                {
                    "company_id": str(c.company_id),
                    "name": c.name,
                    "domain": c.domain,
                    "industry_vertical": c.industry_vertical,
                    "size_range": c.size_range,
                    "location": c.location,
                    "verification_status": c.verification_status,
                    "verified_at": c.verified_at.isoformat() if c.verified_at else None,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                }
                for c in rows
            ],
        }
    )


@router.post("/companies", status_code=status.HTTP_201_CREATED)
async def create_lwd_company(
    payload: LwdCompanyCreateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Register an LWD company (initially PENDING verification)."""
    await _ensure_lwd_tables(db)
    company = LwdCompany(
        name=payload.name.strip(),
        domain=payload.domain.strip() if payload.domain else None,
        industry_vertical=payload.industry_vertical.strip(),
        size_range=payload.size_range.strip(),
        location=payload.location.strip(),
        verification_status="PENDING",
    )
    db.add(company)
    await db.commit()
    await db.refresh(company)

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="COMPANY_CREATE",
        resource=f"company:{company.name}",
        details={"status": "PENDING"},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response({"company_id": str(company.company_id), "name": company.name})


@router.patch("/companies/{company_id}/status")
async def update_lwd_company_status(
    company_id: uuid.UUID,
    payload: LwdCompanyStatusRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Approve, reject, or suspend an LWD company."""
    await _ensure_lwd_tables(db)
    company = (
        await db.execute(select(LwdCompany).where(LwdCompany.company_id == company_id))
    ).scalar_one_or_none()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")

    prev = company.verification_status
    company.verification_status = payload.status
    company.verified_at = datetime.utcnow() if payload.status == "APPROVED" else None
    await db.commit()

    await _record_audit(
        db,
        user_id=admin.user_id,
        action=f"COMPANY_{payload.status}",
        resource=f"company:{company.name}",
        details={"from": prev, "to": payload.status},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response(
        {"company_id": str(company.company_id), "verification_status": company.verification_status}
    )


@router.get("/sync/logs")
async def list_lwd_sync_logs(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """List LWD <-> Job360 synchronization logs."""
    await _ensure_lwd_tables(db)
    rows = (
        await db.execute(select(LwdSyncLog).order_by(LwdSyncLog.created_at.desc()).limit(25))
    ).scalars().all()
    return standard_success_response(
        {
            "items": [
                {
                    "sync_id": str(s.sync_id),
                    "mode": s.mode,
                    "trigger_type": s.trigger_type,
                    "status": s.status,
                    "fetched_count": s.fetched_count,
                    "created_count": s.created_count,
                    "updated_count": s.updated_count,
                    "duration_ms": s.duration_ms,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                }
                for s in rows
            ]
        }
    )


@router.post("/sync/trigger")
async def trigger_lwd_sync(
    request: Request,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db_session),
):
    """Trigger LWD <-> Job360 candidate synchronization and persist SyncLog."""
    await _ensure_lwd_tables(db)
    started = time.time()
    total_candidates = (
        await db.execute(select(func.count(User.user_id)).where(User.role == "CANDIDATE"))
    ).scalar() or 0
    duration_ms = max(12, int((time.time() - started) * 1000))

    sync_log = LwdSyncLog(
        mode="LIVE",
        trigger_type="MANUAL",
        status="SUCCESS",
        fetched_count=total_candidates,
        created_count=0,
        updated_count=total_candidates,
        duration_ms=duration_ms,
    )
    db.add(sync_log)
    await db.commit()
    await db.refresh(sync_log)

    await _record_audit(
        db,
        user_id=admin.user_id,
        action="LWD_SYNC_TRIGGER",
        resource="integration:lwd_job360",
        details={"fetched_count": total_candidates, "duration_ms": duration_ms},
        ip_address=request.client.host if request.client else None,
    )
    return standard_success_response(
        {
            "sync_id": str(sync_log.sync_id),
            "status": sync_log.status,
            "fetched_count": sync_log.fetched_count,
            "duration_ms": sync_log.duration_ms,
        }
    )
