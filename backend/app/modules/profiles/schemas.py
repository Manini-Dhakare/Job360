"""Profiles Domain Schemas"""
from typing import Dict, List, Optional
from pydantic import BaseModel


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


class EducationPayload(BaseModel):
    institution: str
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    gpa: Optional[float] = None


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
