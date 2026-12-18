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
    full_name: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = None
    linkedin_url: Optional[str] = Field(default=None, max_length=500)
    headline: Optional[str] = Field(default=None, max_length=255)
    bio: Optional[str] = Field(default=None, max_length=4000)
    target_role: Optional[str] = Field(default=None, max_length=500)
    yoe: Optional[float] = Field(default=None, ge=0.0, le=60.0)
    location: Optional[str] = Field(default=None, max_length=500)
    remote_pref: Optional[str] = Field(default=None, max_length=20)
    skills: Optional[List[str]] = Field(default=None, max_length=150)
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
    institution: str = Field(..., min_length=1, max_length=255)
    degree: Optional[str] = Field(default=None, max_length=255)
    field_of_study: Optional[str] = Field(default=None, max_length=255)
    start_date: Optional[str] = Field(default=None, max_length=50)
    end_date: Optional[str] = Field(default=None, max_length=50)
    gpa: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class ExperiencePayload(BaseModel):
    company: str = Field(..., min_length=1, max_length=255)
    title: str = Field(..., min_length=1, max_length=255)
    location: Optional[str] = Field(default=None, max_length=255)
    start_date: Optional[str] = Field(default=None, max_length=50)
    end_date: Optional[str] = Field(default=None, max_length=50)
    is_current: bool = False
    bullets: Optional[List[str]] = Field(default=None, max_length=30)


class ProfileSkillAddRequest(BaseModel):
    skill_names: List[str] = Field(..., max_length=100)
