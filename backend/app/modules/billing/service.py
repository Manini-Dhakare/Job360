"""Billing & Daily Free Credit Ledger Service (Module 1 / Squad 1)"""
import uuid
from datetime import datetime
from typing import Dict, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.billing.models import Credit, CreditTransaction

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

        last_day = credit.last_refill_at.date() if credit.last_refill_at else None
        today = now.date()
        if last_day is None or last_day < today:
            refill_amount = max(0, DAILY_FREE_CREDITS - credit.balance)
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


async def apply_coupon_discount(db, price_inr: float, coupon_code: str | None) -> tuple[float, float, str | None]:
    """Validate an active Coupon and return (discount_inr, final_inr, normalized_code)."""
    if not coupon_code or not coupon_code.strip():
        return 0.0, float(price_inr), None
    from sqlalchemy import select
    from app.modules.billing.models import Coupon

    code = coupon_code.strip().upper()
    coupon = (
        await db.execute(select(Coupon).where(Coupon.code == code, Coupon.is_active.is_(True)))
    ).scalar_one_or_none()
    if not coupon:
        raise ValueError(f"Invalid or inactive promotion code '{code}'")
    if coupon.max_uses and coupon.used_count >= coupon.max_uses:
        raise ValueError(f"Promotion code '{code}' has reached its usage limit")

    if (coupon.discount_type or "").upper() == "PERCENT":
        discount = round(float(price_inr) * (float(coupon.discount_value) / 100.0), 2)
    else:
        discount = round(float(coupon.discount_value), 2)
    discount = min(discount, max(0.0, float(price_inr) - 1.0))
    final_inr = round(max(1.0, float(price_inr) - discount), 2)
    return discount, final_inr, code


async def create_razorpay_order(db, user_id, plan_slug: str, coupon_code: str | None = None):
    """Create a Razorpay order in INR paise for the requested SubscriptionPlan."""
    import httpx
    from sqlalchemy import select
    from app.core.config import settings
    from app.modules.billing.models import SubscriptionPlan

    plan = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.slug == plan_slug))
    ).scalar_one_or_none()
    if not plan:
        raise ValueError(f"Plan '{plan_slug}' not found")
    if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        raise ValueError("Razorpay credentials are not configured")

    discount_inr, final_inr, normalized_code = await apply_coupon_discount(db, float(plan.price_inr), coupon_code)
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
    """Verify Razorpay HMAC-SHA256 signature and atomically grant plan credits."""
    import hashlib
    import hmac
    from datetime import datetime, timedelta
    from sqlalchemy import select
    from app.core.config import settings
    from app.modules.billing.models import (
        CreditBalance,
        CreditTransaction,
        PaymentTransaction,
        Subscription,
        SubscriptionPlan,
    )

    expected = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode("utf-8"),
        f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, razorpay_signature):
        raise ValueError("Invalid Razorpay payment signature")

    existing_tx = (
        await db.execute(
            select(CreditTransaction).where(CreditTransaction.reference_id == razorpay_payment_id)
        )
    ).scalar_one_or_none()
    if existing_tx:
        return {"verified": True, "already_processed": True, "payment_id": razorpay_payment_id}

    plan = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.slug == plan_slug))
    ).scalar_one_or_none()
    credits_to_add = plan.credits_quota if plan else 150

    balance = (
        await db.execute(select(CreditBalance).where(CreditBalance.user_id == user_id))
    ).scalar_one_or_none()
    if not balance:
        balance = CreditBalance(user_id=user_id, available_credits=0)
        db.add(balance)
    balance.available_credits += credits_to_add

    db.add(
        CreditTransaction(
            user_id=user_id,
            amount=credits_to_add,
            transaction_type="TOPUP",
            reference_id=razorpay_payment_id,
            description=f"Razorpay {plan.name if plan else plan_slug} plan purchase",
        )
    )
    if plan:
        db.add(
            Subscription(
                user_id=user_id,
                plan_id=plan.plan_id,
                status="ACTIVE",
                current_period_start=datetime.utcnow(),
                current_period_end=datetime.utcnow() + timedelta(days=plan.duration_days),
            )
        )

    existing_payment = (
        await db.execute(
            select(PaymentTransaction).where(
                PaymentTransaction.gateway_payment_id == razorpay_payment_id
            )
        )
    ).scalar_one_or_none()
    if not existing_payment:
        gross_amount = int(getattr(plan, "price_inr", 0) or 0)
        tax_gst_amount = round(gross_amount * 0.18)
        gateway_fee = round(gross_amount * 0.02)
        net_amount = max(0, gross_amount - tax_gst_amount - gateway_fee)
        db.add(
            PaymentTransaction(
                user_id=user_id,
                source="JOB360",
                plan_name=plan.name if plan else plan_slug,
                gross_amount=gross_amount,
                discount_amount=0,
                tax_gst_amount=tax_gst_amount,
                gateway_fee=gateway_fee,
                net_amount=net_amount,
                currency="INR",
                gateway="RAZORPAY",
                gateway_payment_id=razorpay_payment_id,
                method="RAZORPAY",
                status="SUCCESSFUL",
                invoice_no=f"INV-{razorpay_payment_id[-10:].upper()}",
                paid_at=datetime.utcnow(),
            )
        )
    await db.commit()
    return {
        "verified": True,
        "payment_id": razorpay_payment_id,
        "credits_added": credits_to_add,
        "available_credits": balance.available_credits,
    }
