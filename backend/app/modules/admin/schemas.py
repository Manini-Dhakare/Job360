"""Admin Schemas (Phase 1 & 3 RBAC, Login, Students, Credits & Subscription Plans)"""
from typing import List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, UUID4, field_validator, model_validator

from app.common.validators import validate_http_url


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)


class StudentStatusUpdateRequest(BaseModel):
    status: Literal["ACTIVE", "INACTIVE", "BANNED"]
    reason: Optional[str] = "Administrative status update"


class StudentProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, max_length=255)
    target_role: Optional[str] = Field(None, max_length=255)
    location: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=50)


class AdminCreditGrantRequest(BaseModel):
    user_id: UUID4
    amount: int = Field(..., ge=-10000, le=10000)
    reason: str = Field(default="Administrative credit adjustment", min_length=3, max_length=255)

    @field_validator("amount")
    @classmethod
    def check_nonzero_amount(cls, v: int) -> int:
        if v == 0:
            raise ValueError("amount must be non-zero")
        return v


class SubscriptionPlanCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    price_inr: int = Field(..., ge=0)
    duration_label: str = Field(default="month", max_length=30)
    duration_days: int = Field(default=30, ge=0)
    discount_pct: int = Field(default=0, ge=0, le=90)
    credits_quota: int = Field(default=40, ge=0)
    ats_limit: int = Field(default=25, ge=-1)
    resume_limit: int = Field(default=5, ge=-1)
    job_alerts: str = Field(default="Daily", max_length=40)
    features: List[str] = Field(default_factory=list)
    is_popular: bool = False
    is_active: bool = True


class SubscriptionPlanUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=80)
    price_inr: Optional[int] = Field(None, ge=0)
    duration_label: Optional[str] = Field(None, max_length=30)
    duration_days: Optional[int] = Field(None, ge=0)
    discount_pct: Optional[int] = Field(None, ge=0, le=90)
    credits_quota: Optional[int] = Field(None, ge=0)
    ats_limit: Optional[int] = Field(None, ge=-1)
    resume_limit: Optional[int] = Field(None, ge=-1)
    job_alerts: Optional[str] = Field(None, max_length=40)
    features: Optional[List[str]] = None
    is_popular: Optional[bool] = None
    is_active: Optional[bool] = None


class SubscriptionExtendRequest(BaseModel):
    days: int = Field(default=30, ge=1, le=365)


class SubscriptionChangePlanRequest(BaseModel):
    tier: Literal["FREE", "PRO", "UNLIMITED"]


class CouponCreateRequest(BaseModel):
    code: str = Field(..., min_length=3, max_length=40)
    discount_type: Literal["PERCENT", "FIXED"] = "PERCENT"
    discount_value: int = Field(..., ge=1)
    eligible_plans: str = Field(default="All Paid", max_length=120)
    min_purchase: int = Field(default=0, ge=0)
    max_uses: int = Field(default=100, ge=1)
    expires_at: Optional[str] = None

    @model_validator(mode="after")
    def validate_discount_bounds(self) -> "CouponCreateRequest":
        if self.discount_type == "PERCENT" and self.discount_value > 100:
            raise ValueError("Percentage discount cannot exceed 100%.")
        return self


class PaymentRecordRequest(BaseModel):
    student_identifier: str = Field(..., min_length=2, description="Student Reg ID, email, or LWD Company name")
    source: Literal["JOB360", "LWD"] = "JOB360"
    plan_name: str = Field(default="Premium", max_length=80)
    gross_amount: int = Field(..., ge=1)
    gateway: Literal["RAZORPAY", "STRIPE"] = "RAZORPAY"
    method: str = Field(default="UPI", max_length=40)
    status: Literal["SUCCESSFUL", "PENDING", "FAILED"] = "SUCCESSFUL"


class AdminJobCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    company_name: str = Field(..., min_length=1, max_length=255)
    location: str = Field(default="Remote", max_length=255)
    description: str = Field(default="Posted via Job360 Admin Portal.", min_length=5)
    source_url: str = Field(default="https://job360.in/jobs", max_length=1000)
    is_remote: bool = True

    @field_validator("source_url")
    @classmethod
    def check_source_url(cls, v: str) -> str:
        validated = validate_http_url(v)
        if not validated:
            raise ValueError("source_url must be a valid http:// or https:// URL")
        return validated


class AdminJobStatusRequest(BaseModel):
    status: Literal["ACTIVE", "CLOSED"]


class LwdCompanyCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    domain: Optional[str] = Field(None, max_length=255)
    industry_vertical: str = Field(default="Product & SaaS", max_length=120)
    size_range: str = Field(default="50-200 employees", max_length=60)
    location: str = Field(default="Bengaluru", max_length=150)


class LwdCompanyStatusRequest(BaseModel):
    status: Literal["PENDING", "APPROVED", "REJECTED", "SUSPENDED"]


class CandidatePrivacyUpdateRequest(BaseModel):
    source: Optional[Literal["job360", "lwd", "hybrid"]] = None
    notice_period_days: Optional[int] = Field(None, ge=0, le=180)
    visibility_consent_given: Optional[bool] = None
    opt_out: Optional[bool] = None
