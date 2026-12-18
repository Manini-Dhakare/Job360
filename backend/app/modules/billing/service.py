"""Billing & Daily Free Credit Ledger Service (Module 1 / Squad 1)"""
import hashlib
import hmac
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.billing.models import (
    Coupon,
    Credit,
    CreditTransaction,
    PaymentTransaction,
    RazorpayOrder,
    Subscription,
    SubscriptionPlan,
)

DAILY_FREE_CREDITS = 5


class BillingService:
    """Manages atomic credit balances, daily free refills, and transaction history."""

    @staticmethod
    async def ensure_daily_free_credits(db: AsyncSession, user_id: uuid.UUID) -> Credit:
        """Ensure user has a Credit row and auto-refresh up to 5 free credits once per UTC day."""
        now = datetime.utcnow()
        res = await db.execute(select(Credit).where(Credit.user_id == user_id))
        credit = res.scalar_one_or_none()

        if not credit:
            try:
                async with db.begin_nested():
                    credit = Credit(
                        user_id=user_id,
                        balance=DAILY_FREE_CREDITS,
                        lifetime_granted=DAILY_FREE_CREDITS,
                        lifetime_consumed=0,
                        last_refill_at=now,
                    )
                    db.add(credit)
                    db.add(
                        CreditTransaction(
                            user_id=user_id,
                            amount=DAILY_FREE_CREDITS,
                            tx_type="BONUS",
                            reason="Welcome starter free credits",
                            idempotency_key=f"init_credits_{user_id}",
                        )
                    )
                await db.commit()
                await db.refresh(credit)
                return credit
            except IntegrityError:
                await db.rollback()
                res = await db.execute(select(Credit).where(Credit.user_id == user_id))
                credit = res.scalar_one()

        last_day = credit.last_refill_at.date() if credit.last_refill_at else None
        today = now.date()
        if last_day is None or last_day < today:
            refill_amount = max(0, DAILY_FREE_CREDITS - credit.balance)
            try:
                async with db.begin_nested():
                    if refill_amount > 0:
                        credit.balance += refill_amount
                        credit.lifetime_granted += refill_amount
                        db.add(
                            CreditTransaction(
                                user_id=user_id,
                                amount=refill_amount,
                                tx_type="REFILL",
                                reason=f"Daily free credit refresh ({DAILY_FREE_CREDITS} credits/day)",
                                idempotency_key=f"daily_refill_{user_id}_{today.isoformat()}",
                            )
                        )
                    credit.last_refill_at = now
                await db.commit()
                await db.refresh(credit)
            except IntegrityError:
                await db.rollback()
                res = await db.execute(select(Credit).where(Credit.user_id == user_id))
                credit = res.scalar_one()

        return credit

    @staticmethod
    async def refill_free_credits(
        db: AsyncSession,
        user_id: uuid.UUID,
        allow_dev_topup: bool = True,
    ) -> Dict:
        """Refill balance up to DAILY_FREE_CREDITS (daily auto-reset + dev top-up when depleted)."""
        credit = await BillingService.ensure_daily_free_credits(db, user_id)
        refilled = 0

        if credit.balance < DAILY_FREE_CREDITS and allow_dev_topup:
            refilled = DAILY_FREE_CREDITS - credit.balance
            credit.balance += refilled
            credit.lifetime_granted += refilled
            credit.last_refill_at = datetime.utcnow()
            db.add(
                CreditTransaction(
                    user_id=user_id,
                    amount=refilled,
                    tx_type="REFILL",
                    reason="Free Starter credit refill",
                    idempotency_key=f"free_refill_{user_id}_{uuid.uuid4().hex}",
                )
            )
            await db.commit()
            await db.refresh(credit)

        return {
            "balance": credit.balance,
            "lifetime_granted": credit.lifetime_granted,
            "lifetime_consumed": credit.lifetime_consumed,
            "daily_allowance": DAILY_FREE_CREDITS,
            "refilled_amount": refilled,
            "last_refill_at": credit.last_refill_at.isoformat() if credit.last_refill_at else None,
        }

    @staticmethod
    async def get_balance(db: AsyncSession, user_id: uuid.UUID) -> Dict:
        credit = await BillingService.ensure_daily_free_credits(db, user_id)
        return {
            "balance": credit.balance,
            "lifetime_granted": credit.lifetime_granted,
            "lifetime_consumed": credit.lifetime_consumed,
            "daily_allowance": DAILY_FREE_CREDITS,
            "last_refill_at": credit.last_refill_at.isoformat() if credit.last_refill_at else None,
        }

    @staticmethod
    async def get_transactions(db: AsyncSession, user_id: uuid.UUID, limit: int = 25) -> List[Dict]:
        res = await db.execute(
            select(CreditTransaction)
            .where(CreditTransaction.user_id == user_id)
            .order_by(CreditTransaction.created_at.desc())
            .limit(limit)
        )
        rows = res.scalars().all()
        return [
            {
                "tx_id": str(tx.tx_id),
                "amount": tx.amount,
                "tx_type": tx.tx_type,
                "reason": tx.reason,
                "created_at": tx.created_at.isoformat(),
            }
            for tx in rows
        ]


async def apply_coupon_discount(
    db,
    price_inr: float,
    coupon_code: str | None,
    plan_slug: Optional[str] = None,
) -> tuple[float, float, str | None]:
    """Validate an active Coupon and return (discount_inr, final_inr, normalized_code)."""
    if not coupon_code or not coupon_code.strip():
        return 0.0, float(price_inr), None

    code = coupon_code.strip().upper()
    coupon = (
        await db.execute(select(Coupon).where(Coupon.code == code, Coupon.is_active.is_(True)))
    ).scalar_one_or_none()
    if not coupon:
        raise ValueError(f"Invalid or inactive promotion code '{code}'")
    if coupon.expires_at and coupon.expires_at < datetime.utcnow():
        raise ValueError(f"Promotion code '{code}' has expired")
    if coupon.max_uses and coupon.used_count >= coupon.max_uses:
        raise ValueError(f"Promotion code '{code}' has reached its usage limit")
    if float(coupon.min_purchase or 0) > float(price_inr):
        raise ValueError(
            f"Promotion code '{code}' requires a minimum purchase of ₹{coupon.min_purchase}"
        )

    elig = (coupon.eligible_plans or "All Paid").strip().lower()
    if plan_slug and elig not in ("all", "all paid", "any", ""):
        allowed = {p.strip().lower() for p in elig.split(",") if p.strip()}
        if plan_slug.strip().lower() not in allowed:
            raise ValueError(f"Promotion code '{code}' is not valid for the '{plan_slug}' plan")

    if (coupon.discount_type or "").upper() == "PERCENT":
        pct = min(100.0, max(0.0, float(coupon.discount_value)))
        discount = round(float(price_inr) * (pct / 100.0), 2)
    else:
        discount = round(max(0.0, float(coupon.discount_value)), 2)
    discount = min(discount, max(0.0, float(price_inr) - 1.0))
    final_inr = round(max(1.0, float(price_inr) - discount), 2)
    return discount, final_inr, code


async def create_razorpay_order(db, user_id, plan_slug: str, coupon_code: str | None = None):
    """Create a Razorpay order in INR paise and persist server-side order binding."""
    import httpx

    plan = (
        await db.execute(
            select(SubscriptionPlan).where(
                SubscriptionPlan.slug == plan_slug,
                SubscriptionPlan.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if not plan:
        raise ValueError(f"Plan '{plan_slug}' not found")
    if plan.price_inr <= 0:
        raise ValueError(f"Plan '{plan_slug}' is free and does not require checkout")
    if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        raise ValueError("Razorpay credentials are not configured")

    discount_inr, final_inr, normalized_code = await apply_coupon_discount(
        db, float(plan.price_inr), coupon_code, plan_slug=plan.slug
    )
    amount_paise = max(100, int(round(final_inr * 100)))
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            "https://api.razorpay.com/v1/orders",
            auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET),
            json={
                "amount": amount_paise,
                "currency": "INR",
                "receipt": f"j360_{str(user_id)[:8]}_{plan.slug}",
                "notes": {
                    "app": "job360",
                    "role": "STUDENT",
                    "user_id": str(user_id),
                    "plan_slug": plan.slug,
                },
            },
        )
        resp.raise_for_status()
        order = resp.json()

    db.add(
        RazorpayOrder(
            order_id=order["id"],
            user_id=user_id,
            plan_slug=plan.slug,
            coupon_code=normalized_code,
            discount_inr=int(round(discount_inr)),
            expected_amount_paise=amount_paise,
            status="CREATED",
        )
    )
    await db.commit()

    return {
        "order_id": order["id"],
        "amount": order["amount"],
        "currency": order["currency"],
        "key_id": settings.RAZORPAY_KEY_ID,
        "plan_name": plan.name,
        "plan_slug": plan.slug,
    }


async def verify_razorpay_payment(
    db,
    user_id,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    plan_slug: str,
):
    """Verify Razorpay HMAC-SHA256 signature against server-bound order and atomically grant plan credits."""
    secret = (settings.RAZORPAY_KEY_SECRET or "").strip()
    if not secret:
        raise ValueError("Razorpay credentials are not configured")

    expected = hmac.new(
        secret.encode("utf-8"),
        f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, razorpay_signature):
        raise ValueError("Invalid Razorpay payment signature")

    order_stmt = select(RazorpayOrder).where(
        RazorpayOrder.order_id == razorpay_order_id,
        RazorpayOrder.user_id == user_id,
    )
    if db.bind and db.bind.dialect.name != "sqlite":
        order_stmt = order_stmt.with_for_update()
    order_row = (await db.execute(order_stmt)).scalar_one_or_none()
    if not order_row:
        raise ValueError("Payment order not found for this account")

    if plan_slug and plan_slug.strip() != order_row.plan_slug:
        raise ValueError("Plan mismatch for payment order")

    idemp_key = f"rzp_pay_{razorpay_payment_id}"
    existing_tx = (
        await db.execute(
            select(CreditTransaction).where(CreditTransaction.idempotency_key == idemp_key)
        )
    ).scalar_one_or_none()
    if existing_tx or order_row.status == "PAID":
        credit_row = (
            await db.execute(select(Credit).where(Credit.user_id == user_id))
        ).scalar_one_or_none()
        return {
            "verified": True,
            "already_processed": True,
            "payment_id": razorpay_payment_id,
            "available_credits": credit_row.balance if credit_row else 0,
        }

    plan = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.slug == order_row.plan_slug))
    ).scalar_one_or_none()
    if not plan:
        raise ValueError(f"Plan '{order_row.plan_slug}' not found")

    credits_to_add = max(0, int(plan.credits_quota))
    credit = await BillingService.ensure_daily_free_credits(db, user_id)
    credit.balance += credits_to_add
    credit.lifetime_granted += credits_to_add

    db.add(
        CreditTransaction(
            user_id=user_id,
            amount=credits_to_add,
            tx_type="REFILL",
            reason=f"Razorpay {plan.name} plan purchase ({razorpay_payment_id})",
            idempotency_key=idemp_key,
        )
    )

    net_inr = max(0, int(round(order_row.expected_amount_paise / 100.0)))
    db.add(
        PaymentTransaction(
            user_id=user_id,
            source="JOB360",
            plan_name=plan.name,
            gross_amount=int(plan.price_inr),
            discount_amount=int(order_row.discount_inr or 0),
            tax_gst_amount=0,
            gateway_fee=0,
            net_amount=net_inr,
            currency="INR",
            gateway="RAZORPAY",
            gateway_payment_id=razorpay_payment_id,
            method="RAZORPAY",
            status="SUCCESSFUL",
            invoice_no=f"J360-{uuid.uuid4().hex[:12].upper()}",
        )
    )

    tier = "UNLIMITED" if plan.slug.lower() == "pro" else "PRO"
    sub = (
        await db.execute(select(Subscription).where(Subscription.user_id == user_id))
    ).scalars().first()
    period_end = datetime.utcnow() + timedelta(days=max(1, int(plan.duration_days or 30)))
    if sub:
        sub.tier = tier
        sub.status = "ACTIVE"
        sub.stripe_subscription_id = razorpay_payment_id
        sub.current_period_end = period_end
    else:
        db.add(
            Subscription(
                user_id=user_id,
                stripe_customer_id=f"rzp_{user_id}",
                stripe_subscription_id=razorpay_payment_id,
                tier=tier,
                status="ACTIVE",
                current_period_end=period_end,
            )
        )

    if order_row.coupon_code:
        coupon = (
            await db.execute(select(Coupon).where(Coupon.code == order_row.coupon_code))
        ).scalar_one_or_none()
        if coupon:
            coupon.used_count += 1
            coupon.revenue_impact += int(order_row.discount_inr or 0)

    order_row.status = "PAID"
    order_row.razorpay_payment_id = razorpay_payment_id
    order_row.paid_at = datetime.utcnow()
    await db.commit()
    await db.refresh(credit)

    return {
        "verified": True,
        "payment_id": razorpay_payment_id,
        "plan_slug": plan.slug,
        "credits_added": credits_to_add,
        "available_credits": credit.balance,
    }
