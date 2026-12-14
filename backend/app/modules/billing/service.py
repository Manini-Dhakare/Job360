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
