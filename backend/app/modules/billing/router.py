"""Billing & Credit Ledger Router (Developer Squad 1)"""
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.responses import standard_success_response
from app.core.config import settings
from app.core.database import get_db_session
from app.core.security import get_current_user
from app.modules.auth.models import User
from app.modules.billing.schemas import CouponValidateRequest, RazorpayCheckoutRequest, RazorpayVerifyRequest
from app.modules.billing.service import (
    BillingService,
    apply_coupon_discount,
    create_razorpay_order,
    verify_razorpay_payment,
)

router = APIRouter()


@router.get("/plans")
async def list_public_plans(db: AsyncSession = Depends(get_db_session)):
    """Return active subscription plans configured in Admin."""
    from sqlalchemy import select
    from app.modules.billing.models import SubscriptionPlan

    rows = (
        await db.execute(
            select(SubscriptionPlan)
            .where(SubscriptionPlan.is_active.is_(True))
            .order_by(SubscriptionPlan.price_inr.asc())
        )
    ).scalars().all()
    return standard_success_response(
        [
            {
                "slug": p.slug,
                "name": p.name,
                "price_inr": int(p.price_inr or 0),
                "credits": int(p.credits_quota or 0),
                "cadence": p.duration_label or "per month",
                "badge": f"{int(p.discount_pct)}% Off" if p.discount_pct else ("Most Popular" if p.is_popular else "Plan"),
                "popular": bool(p.is_popular),
                "features": list(p.features or []),
            }
            for p in rows
            if int(p.price_inr or 0) > 0
        ]
    )


@router.post("/validate-coupon")
async def validate_coupon(
    payload: CouponValidateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Validate a promotion code and return the discounted amount."""
    from sqlalchemy import select
    from app.modules.billing.models import SubscriptionPlan

    plan = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.slug == payload.plan_slug))
    ).scalar_one_or_none()
    fallback_prices = {"starter": 199.0, "pro": 499.0, "executive": 999.0}
    subtotal_inr = float(plan.price_inr) if plan else fallback_prices.get(payload.plan_slug)
    if subtotal_inr is None:
        raise HTTPException(status_code=404, detail=f"Plan '{payload.plan_slug}' not found")
    try:
        discount_inr, final_inr, code = await apply_coupon_discount(db, subtotal_inr, payload.coupon_code, plan_slug=payload.plan_slug)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return standard_success_response(
        {
            "coupon_code": code,
            "subtotal_inr": subtotal_inr,
            "discount_inr": discount_inr,
            "final_inr": final_inr,
        }
    )


@router.post("/checkout")
async def create_checkout_session(
    payload: RazorpayCheckoutRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Create a Razorpay order for the selected subscription plan."""
    try:
        data = await create_razorpay_order(db, current_user.user_id, payload.plan_slug, payload.coupon_code)
        return standard_success_response(data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/verify")
async def verify_checkout_payment(
    payload: RazorpayVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Verify Razorpay payment signature and credit the user's account."""
    try:
        data = await verify_razorpay_payment(
            db,
            current_user.user_id,
            payload.razorpay_order_id,
            payload.razorpay_payment_id,
            payload.razorpay_signature,
            payload.plan_slug,
        )
        return standard_success_response(data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: Optional[str] = Header(default=None),
):
    """Handle Razorpay webhooks with HMAC-SHA256 signature verification."""
    import hashlib
    import hmac

    raw_body = await request.body()
    if settings.RAZORPAY_WEBHOOK_SECRET:
        expected = hmac.new(
            settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        if not x_razorpay_signature or not hmac.compare_digest(expected, x_razorpay_signature):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Razorpay webhook signature")
    return standard_success_response({"received": True})


@router.get("/balance")
async def get_credit_balance(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Fetch current credit balance (with daily free refresh) for authenticated user."""
    data = await BillingService.get_balance(db, current_user.user_id)
    return standard_success_response(data)


@router.get("/transactions")
async def get_transaction_history(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Fetch immutable credit audit trail for authenticated user."""
    data = await BillingService.get_transactions(db, current_user.user_id)
    return standard_success_response(data)


@router.post("/refill-free")
async def refill_free_credits(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Refresh free starter credits up to daily allowance."""
    allow_dev_topup = settings.ENVIRONMENT.lower() != "production"
    data = await BillingService.refill_free_credits(
        db,
        current_user.user_id,
        allow_dev_topup=allow_dev_topup,
    )
    return standard_success_response(data)
