"""Billing & Credit Ledger Router (Developer Squad 1)"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.responses import standard_success_response
from app.core.config import settings
from app.core.database import get_db_session
from app.core.security import get_current_user
from app.modules.auth.models import User
from app.modules.billing.service import BillingService

router = APIRouter()


@router.post("/checkout")
async def create_checkout_session(current_user: User = Depends(get_current_user)):
    """Create Stripe Checkout session for Pro/Unlimited subscription or credit pack."""
    _ = current_user
    return {"message": "Endpoint stub - ready for implementation"}


@router.post("/webhook")
async def stripe_webhook():
    """Handle Stripe webhooks with cryptographic signature verification."""
    return {"message": "Endpoint stub - ready for implementation"}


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
