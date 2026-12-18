"""Pydantic v2 Schemas for the AI Resume Builder."""
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

from app.common.validators import validate_http_url


class EducationEntry(BaseModel):
    institution: str = Field(default="", max_length=255)
    degree: str = Field(default="", max_length=255)
    field_of_study: str = Field(default="", max_length=255)
    location: str = Field(default="", max_length=255)
    start_date: str = Field(default="", max_length=50)
    end_date: str = Field(default="", max_length=50)
    score: str = Field(default="", max_length=50)
    highlights: str = Field(default="", max_length=1500)


class ExperienceEntry(BaseModel):
    company: str = Field(default="", max_length=255)
    role: str = Field(default="", max_length=255)
    location: str = Field(default="", max_length=255)
    start_date: str = Field(default="", max_length=50)
    end_date: str = Field(default="", max_length=50)
    details: str = Field(default="", max_length=2500)
    bullets: List[str] = Field(default_factory=list, max_length=25)


class InternshipEntry(BaseModel):
    company: str = Field(default="", max_length=255)
    role: str = Field(default="", max_length=255)
    location: str = Field(default="", max_length=255)
    duration: str = Field(default="", max_length=100)
    details: str = Field(default="", max_length=2500)
    bullets: List[str] = Field(default_factory=list, max_length=20)


def _normalize_safe_web_url(v: str) -> str:
    cleaned = (v or "").strip()
    if not cleaned:
        return ""
    # Allow scheme-less domain inputs like "linkedin.com/in/aarav" while blocking
    # dangerous schemes (javascript:, data:, vbscript:, file:) via validate_http_url.
    first_part = cleaned.split("/", 1)[0]
    if "://" not in cleaned and ":" not in first_part and not cleaned.startswith("/") and "." in first_part:
        cleaned = f"https://{cleaned}"
    return validate_http_url(cleaned) or ""


class ProjectEntry(BaseModel):
    name: str = Field(default="", max_length=255)
    tech_stack: str = Field(default="", max_length=500)
    link: str = Field(default="", max_length=500)
    duration: str = Field(default="", max_length=100)
    details: str = Field(default="", max_length=2500)
    bullets: List[str] = Field(default_factory=list, max_length=20)

    @field_validator("link")
    @classmethod
    def check_link_url(cls, v: str) -> str:
        return _normalize_safe_web_url(v)


class CertificationEntry(BaseModel):
    name: str = Field(default="", max_length=255)
    issuer: str = Field(default="", max_length=255)
    year: str = Field(default="", max_length=40)


class AchievementEntry(BaseModel):
    title: str = Field(default="", max_length=255)
    description: str = Field(default="", max_length=1500)


class SkillGroup(BaseModel):
    category: str = Field(..., max_length=120)
    items: List[str] = Field(default_factory=list, max_length=80)


class BuilderPersonalInfo(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=160)
    target_role: str = Field(default="", max_length=255)
    email: str = Field(..., min_length=3, max_length=200)
    phone: str = Field(default="", max_length=60)
    location: str = Field(default="", max_length=255)
    linkedin_url: str = Field(default="", max_length=500)
    github_url: str = Field(default="", max_length=500)
    portfolio_url: str = Field(default="", max_length=500)
    summary_notes: str = Field(default="", max_length=4000)

    @field_validator("linkedin_url", "github_url", "portfolio_url")
    @classmethod
    def check_profile_urls(cls, v: str) -> str:
        return _normalize_safe_web_url(v)


class ResumeBuilderGenerateRequest(BaseModel):
    template_id: str = "executive-classic"
    personal: BuilderPersonalInfo
    education: List[EducationEntry] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    experience: List[ExperienceEntry] = Field(default_factory=list)
    internships: List[InternshipEntry] = Field(default_factory=list)
    projects: List[ProjectEntry] = Field(default_factory=list)
    certifications: List[CertificationEntry] = Field(default_factory=list)
    achievements: List[AchievementEntry] = Field(default_factory=list)


class GeneratedResumeContent(BaseModel):
    personal: BuilderPersonalInfo
    summary: str = ""
    skill_groups: List[SkillGroup] = Field(default_factory=list)
    education: List[EducationEntry] = Field(default_factory=list)
    experience: List[ExperienceEntry] = Field(default_factory=list)
    internships: List[InternshipEntry] = Field(default_factory=list)
    projects: List[ProjectEntry] = Field(default_factory=list)
    certifications: List[CertificationEntry] = Field(default_factory=list)
    achievements: List[AchievementEntry] = Field(default_factory=list)


class ResumeBuilderUpdateRequest(BaseModel):
    template_id: Optional[str] = None
    title: Optional[str] = None
    generated_data: GeneratedResumeContent
