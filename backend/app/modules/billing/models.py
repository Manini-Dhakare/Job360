"""Billing & Credits Models (Section 8.2: credits, credit_transactions, subscriptions, subscription_plans)"""
import uuid
from datetime import datetime
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Enum, ForeignKey, Integer, String
from app.core.database import Base
from app.core.db_types import GUID, JSONType


class Credit(Base):
    __tablename__ = "credits"

    credit_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.user_id"), unique=True, nullable=False, index=True)
    balance = Column(Integer, default=5, nullable=False)
    lifetime_granted = Column(Integer, default=5, nullable=False)
    lifetime_consumed = Column(Integer, default=0, nullable=False)
    last_refill_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("balance >= 0", name="check_positive_credit_balance"),
    )


class CreditTransaction(Base):
    __tablename__ = "credit_transactions"

    tx_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.user_id"), nullable=False, index=True)
    amount = Column(Integer, nullable=False)
    tx_type = Column(Enum("REFILL", "CONSUME", "REFUND", "BONUS", name="credit_tx_type_enum"), nullable=False)
    reason = Column(String(255), nullable=False)
    idempotency_key = Column(String(255), unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Subscription(Base):
    __tablename__ = "subscriptions"

    sub_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.user_id"), nullable=False, index=True)
    stripe_customer_id = Column(String(255), unique=True, nullable=False)
    stripe_subscription_id = Column(String(255), nullable=True)
    tier = Column(Enum("FREE", "PRO", "UNLIMITED", name="subscription_tier_enum"), default="FREE", nullable=False)
    status = Column(Enum("ACTIVE", "PAST_DUE", "CANCELED", name="subscription_status_enum"), default="ACTIVE", nullable=False)
    current_period_end = Column(DateTime, nullable=True)


class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"

    plan_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    name = Column(String(80), nullable=False)
    slug = Column(String(80), unique=True, nullable=False, index=True)
    price_inr = Column(Integer, default=0, nullable=False)
    duration_label = Column(String(30), default="month", nullable=False)
    duration_days = Column(Integer, default=30, nullable=False)
    discount_pct = Column(Integer, default=0, nullable=False)
    credits_quota = Column(Integer, default=5, nullable=False)
    ats_limit = Column(Integer, default=3, nullable=False)  # -1 = Unlimited
    resume_limit = Column(Integer, default=1, nullable=False)  # -1 = Unlimited
    job_alerts = Column(String(40), default="Off", nullable=False)
    features = Column(JSONType(), default=list, nullable=False)
    is_popular = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"

    tx_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.user_id"), nullable=True, index=True)
    source = Column(String(20), default="JOB360", nullable=False, index=True)  # JOB360 | LWD
    payer_name = Column(String(120), nullable=True)
    plan_name = Column(String(80), default="Premium", nullable=False)
    gross_amount = Column(Integer, nullable=False)
    discount_amount = Column(Integer, default=0, nullable=False)
    tax_gst_amount = Column(Integer, default=0, nullable=False)
    gateway_fee = Column(Integer, default=0, nullable=False)
    net_amount = Column(Integer, nullable=False)
    currency = Column(String(10), default="INR", nullable=False)
    gateway = Column(String(30), default="RAZORPAY", nullable=False)
    gateway_payment_id = Column(String(120), unique=True, nullable=False)
    method = Column(String(40), default="UPI", nullable=False)
    status = Column(String(30), default="SUCCESSFUL", nullable=False, index=True)
    is_renewal = Column(Boolean, default=False, nullable=False)
    invoice_no = Column(String(50), unique=True, nullable=False)
    paid_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Coupon(Base):
    __tablename__ = "coupons"

    coupon_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    code = Column(String(40), unique=True, nullable=False, index=True)
    discount_type = Column(String(20), default="PERCENT", nullable=False)  # PERCENT | FIXED
    discount_value = Column(Integer, nullable=False)
    eligible_plans = Column(String(120), default="All Paid", nullable=False)
    min_purchase = Column(Integer, default=0, nullable=False)
    max_uses = Column(Integer, default=100, nullable=False)
    used_count = Column(Integer, default=0, nullable=False)
    revenue_impact = Column(Integer, default=0, nullable=False)
    expires_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class RazorpayOrder(Base):
    __tablename__ = "razorpay_orders"

    order_id = Column(String(120), primary_key=True)
    user_id = Column(GUID(), ForeignKey("users.user_id"), nullable=False, index=True)
    plan_slug = Column(String(80), nullable=False)
    coupon_code = Column(String(40), nullable=True)
    discount_inr = Column(Integer, default=0, nullable=False)
    expected_amount_paise = Column(Integer, nullable=False)
    status = Column(String(20), default="CREATED", nullable=False)  # CREATED | PAID
    razorpay_payment_id = Column(String(120), unique=True, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    paid_at = Column(DateTime, nullable=True)
