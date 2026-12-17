"""Referral & Outreach Studio Schemas"""
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

from app.common.validators import validate_http_url


class OutreachGenerateRequest(BaseModel):
    job_id: Optional[str] = None
    company: str
    role: str
    job_description: Optional[str] = None
    contact_id: Optional[str] = None
    contact_name: Optional[str] = None
    recipient_designation: Optional[str] = None
    recipient_category: str = "Employee"  # Employee | Alumni | Recruiter | Hiring Manager
    recipient_linkedin: Optional[str] = None
    message_type: str = "referral"  # referral | email | followup
    tone: str = "professional"  # backward compatibility
    regenerate_count: int = 0
    selected_skills: Optional[List[str]] = None
    selected_projects: Optional[List[str]] = None
    selected_experience: Optional[List[str]] = None
    is_fresher: Optional[bool] = None
    experience_level: Optional[str] = None

    @field_validator("recipient_linkedin")
    @classmethod
    def validate_recipient_linkedin(cls, v: Optional[str]) -> Optional[str]:
        return validate_http_url(v)


class FollowupGenerateRequest(BaseModel):
    log_id: str
    cadence_days: int = Field(default=5, ge=1, le=30)  # 3, 5, 7


class OutreachCreateRequest(BaseModel):
    contact_id: Optional[str] = None
    job_id: Optional[str] = None
    company: str
    role: str
    contact_name: Optional[str] = None
    recipient_designation: Optional[str] = None
    recipient_category: str = "Employee"
    recipient_linkedin: Optional[str] = None
    message_type: str = "Referral DM"
    tone: str = "professional"
    variation: str = "Professional"  # Professional | Friendly | Concise
    follow_up_days: int = 5
    message_body: str
    status: str = "Sent"  # Draft | Sent | Replied | Follow-up | Referred | Rejected

    @field_validator("recipient_linkedin")
    @classmethod
    def validate_recipient_linkedin(cls, v: Optional[str]) -> Optional[str]:
        return validate_http_url(v)


class OutreachStatusUpdateRequest(BaseModel):
    status: str  # Draft | Sent | Replied | Follow-up | Referred | Rejected


class ContactCreateRequest(BaseModel):
    name: str
    designation: Optional[str] = None
    company: str
    category: str = "Employee"  # Employee | Alumni | Recruiter | Hiring Manager
    linkedin_url: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("linkedin_url")
    @classmethod
    def validate_linkedin_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_http_url(v)
