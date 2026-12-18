"""Referral & Outreach Studio Schemas"""
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

from app.common.validators import validate_http_url


class OutreachGenerateRequest(BaseModel):
    job_id: Optional[str] = Field(default=None, max_length=64)
    company: str = Field(..., min_length=1, max_length=255)
    role: str = Field(..., min_length=1, max_length=255)
    job_description: Optional[str] = Field(default=None, max_length=20000)
    contact_id: Optional[str] = Field(default=None, max_length=64)
    contact_name: Optional[str] = Field(default=None, max_length=255)
    recipient_designation: Optional[str] = Field(default=None, max_length=255)
    recipient_category: str = Field(default="Employee", max_length=64)
    recipient_linkedin: Optional[str] = Field(default=None, max_length=500)
    message_type: str = Field(default="referral", max_length=40)
    tone: str = Field(default="professional", max_length=40)
    regenerate_count: int = Field(default=0, ge=0, le=50)
    selected_skills: Optional[List[str]] = Field(default=None, max_length=50)
    selected_projects: Optional[List[str]] = Field(default=None, max_length=20)
    selected_experience: Optional[List[str]] = Field(default=None, max_length=20)
    is_fresher: Optional[bool] = None
    experience_level: Optional[str] = Field(default=None, max_length=64)

    @field_validator("recipient_linkedin")
    @classmethod
    def validate_recipient_linkedin(cls, v: Optional[str]) -> Optional[str]:
        return validate_http_url(v)


class FollowupGenerateRequest(BaseModel):
    log_id: str = Field(..., min_length=1, max_length=64)
    cadence_days: int = Field(default=5, ge=1, le=30)


class OutreachCreateRequest(BaseModel):
    contact_id: Optional[str] = Field(default=None, max_length=64)
    job_id: Optional[str] = Field(default=None, max_length=64)
    company: str = Field(..., min_length=1, max_length=255)
    role: str = Field(..., min_length=1, max_length=255)
    contact_name: Optional[str] = Field(default=None, max_length=255)
    recipient_designation: Optional[str] = Field(default=None, max_length=255)
    recipient_category: str = Field(default="Employee", max_length=64)
    recipient_linkedin: Optional[str] = Field(default=None, max_length=500)
    message_type: str = Field(default="Referral DM", max_length=40)
    tone: str = Field(default="professional", max_length=40)
    variation: str = Field(default="Professional", max_length=40)
    follow_up_days: int = Field(default=5, ge=1, le=30)
    message_body: str = Field(..., min_length=1, max_length=10000)
    status: str = Field(default="Sent", max_length=40)

    @field_validator("recipient_linkedin")
    @classmethod
    def validate_recipient_linkedin(cls, v: Optional[str]) -> Optional[str]:
        return validate_http_url(v)


class OutreachStatusUpdateRequest(BaseModel):
    status: str = Field(..., min_length=1, max_length=40)


class ContactCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    designation: Optional[str] = Field(default=None, max_length=255)
    company: str = Field(..., min_length=1, max_length=255)
    category: str = Field(default="Employee", max_length=64)
    linkedin_url: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("linkedin_url")
    @classmethod
    def validate_linkedin_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_http_url(v)
