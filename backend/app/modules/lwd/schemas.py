"""Pydantic Schemas for LWD Integration Bridge"""
from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, Field


class LwdConsentPayload(BaseModel):
    discoverableInLwd: bool
    allowResumeView: bool
    allowContactUnlock: bool


class LwdEligibleCandidate(BaseModel):
    job360CandidateId: str
    studentRegId: Optional[str] = None
    fullName: Optional[str] = None
    headline: Optional[str] = None
    targetRole: Optional[str] = None
    yoe: Optional[float] = None
    location: Optional[str] = None
    remotePref: Optional[str] = None
    skills: List[Any] = Field(default_factory=list)
    noticePeriodDays: int = 0
    primaryResumeId: Optional[str] = None
    consent: LwdConsentPayload
    updatedAt: Optional[datetime] = None


class LwdCandidateStatusWebhook(BaseModel):
    job360CandidateId: str
    noticePeriodDays: Optional[int] = None
    source: Optional[str] = None  # job360 | lwd | hybrid
    discoverableInLwd: Optional[bool] = None


class LwdPublishedJobPayload(BaseModel):
    lwdJobId: str
    companyName: Optional[str] = "LWD Employer"
    title: str
    department: Optional[str] = None
    location: Optional[str] = None
    workMode: Optional[str] = None
    employmentType: Optional[str] = None
    experience: Optional[Any] = None
    experienceMin: Optional[int] = 0
    salaryRange: Optional[Any] = None
    skills: List[Any] = Field(default_factory=list)
    description: str = ""
    applyUrl: Optional[str] = None
    status: str = "ACTIVE"


class LwdJobSyncRequest(BaseModel):
    jobs: List[LwdPublishedJobPayload] = Field(default_factory=list)


class LwdPaymentRecordRequest(BaseModel):
    razorpay_payment_id: Optional[str] = Field(default=None, max_length=120)
    payment_id: Optional[str] = Field(default=None, max_length=120)
    amount_inr: int = Field(default=0, ge=0, le=10_000_000)
    company_name: str = Field(default="Company", max_length=120)
    plan_slug: str = Field(default="plan", max_length=80)
