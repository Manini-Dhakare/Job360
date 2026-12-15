"""Profiles Domain Schemas"""
import re
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, field_validator

from app.common.validators import validate_http_url


def normalize_and_validate_phone(value: Optional[str]) -> Optional[str]:
    """Validate phone number as 10 digits with optional +<country_code> prefix."""
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        return ""
    if re.fullmatch(r"[0-9]{10}", cleaned) or re.fullmatch(
        r"\+[1-9][0-9]{0,3} [0-9]{10}", cleaned
    ):
        return cleaned
    raise ValueError(
        "Mobile number must be exactly 10 digits (numbers only) with an optional country code."
    )


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    linkedin_url: Optional[str] = None
    headline: Optional[str] = None
    bio: Optional[str] = None
    target_role: Optional[str] = None
    yoe: Optional[float] = None
    location: Optional[str] = None
    remote_pref: Optional[str] = None
    skills: Optional[List[str]] = None
    equal_employment: Optional[Dict[str, str]] = None
    employer_discoverable: Optional[bool] = None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return normalize_and_validate_phone(v)

    @field_validator("linkedin_url")
    @classmethod
    def validate_linkedin_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_http_url(v)


class EducationPayload(BaseModel):
    institution: str
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    gpa: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class ExperiencePayload(BaseModel):
    company: str
    title: str
    location: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    is_current: bool = False
    bullets: Optional[List[str]] = None


class ProfileSkillAddRequest(BaseModel):
    skill_names: List[str]
