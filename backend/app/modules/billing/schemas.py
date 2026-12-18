"""Billing Schemas (Section 9.2)"""
from typing import Literal
from pydantic import BaseModel


class CheckoutSessionRequest(BaseModel):
    price_id: str
    mode: Literal["payment", "subscription"]


from typing import Optional

class RazorpayCheckoutRequest(BaseModel):
    plan_slug: str = "premium"
    coupon_code: Optional[str] = None


class CouponValidateRequest(BaseModel):
    plan_slug: str = "premium"
    coupon_code: str


class RazorpayVerifyRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    plan_slug: str = "premium"
