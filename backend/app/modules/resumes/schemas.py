"""Pydantic v2 Schemas for the AI Resume Builder."""
import re
from typing import List, Optional
from urllib.parse import urlparse
from pydantic import BaseModel, EmailStr, Field, TypeAdapter, field_validator, model_validator

from app.modules.auth.schemas import validate_registration_phone

_EMAIL_ADAPTER = TypeAdapter(EmailStr)


def _validate_resume_url(value: str, required_host: str | None = None) -> str:
    trimmed = (value or "").strip()
    if not trimmed:
        return ""
    if any(ch.isspace() for ch in trimmed):
        raise ValueError("URL cannot contain spaces.")
    if trimmed.lower().startswith(("javascript:", "data:", "vbscript:")):
        raise ValueError("Invalid URL scheme.")
    normalized = trimmed if re.match(r"^https?://", trimmed, re.I) else f"https://{trimmed}"
    parsed = urlparse(normalized)
    host = (parsed.hostname or "").lower()
    if not host or "." not in host or host.startswith(".") or host.endswith("."):
        raise ValueError("Please enter a valid URL with a domain.")
    tld = host.rsplit(".", 1)[-1]
    if not re.fullmatch(r"[a-zA-Z]{2,}", tld):
        raise ValueError("Please enter a valid URL with a valid domain extension.")
    if required_host and required_host not in host:
        raise ValueError(f"URL must be a valid {required_host} link.")
    return trimmed


class EducationEntry(BaseModel):
    institution: str = ""
    degree: str = ""
    field_of_study: str = ""
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    score: str = ""
    highlights: str = ""

    @field_validator("institution")
    @classmethod
    def validate_institution(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if cleaned and (not re.search(r"[a-zA-Z]", cleaned) or re.fullmatch(r"[0-9\s.,-]+", cleaned)):
            raise ValueError("Institution must be a valid name (not just numbers).")
        return cleaned

    @field_validator("degree")
    @classmethod
    def validate_degree(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if cleaned and (re.search(r"[0-9]", cleaned) or not re.search(r"[a-zA-Z]", cleaned)):
            raise ValueError("Degree must contain text only (no numbers).")
        return cleaned

    @field_validator("field_of_study")
    @classmethod
    def validate_branch(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if cleaned and (re.search(r"[0-9]", cleaned) or not re.search(r"[a-zA-Z]", cleaned)):
            raise ValueError("Branch must contain text only (no numbers).")
        return cleaned

    @field_validator("score")
    @classmethod
    def validate_score(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            return ""
        cgpa_match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:/\s*10)?\s*(?:cgpa)?", cleaned, re.I)
        if cgpa_match:
            val = float(cgpa_match.group(1))
            if not (0.0 <= val <= 10.0) and "/" not in cleaned and "cgpa" not in cleaned.lower():
                if not (0.0 <= val <= 100.0):
                    raise ValueError("Score must be between 0 and 100 (or 0.0–10.0 for CGPA).")
            elif ("/" in cleaned or "cgpa" in cleaned.lower()) and not (0.0 <= val <= 10.0):
                raise ValueError("CGPA must be between 0.0 and 10.0.")
            return cleaned
        pct_match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%", cleaned)
        if pct_match and 0.0 <= float(pct_match.group(1)) <= 100.0:
            return cleaned
        ratio_match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", cleaned)
        if ratio_match:
            num, scale = float(ratio_match.group(1)), float(ratio_match.group(2))
            if scale > 0 and 0.0 <= num <= scale:
                return cleaned
        raise ValueError("CGPA / Score must be numeric (e.g., 8.8, 8.8/10, or 88%).")

    @model_validator(mode="after")
    def validate_years(self) -> "EducationEntry":
        for label, yr in (("Start Year", self.start_date), ("End Year", self.end_date)):
            cleaned = (yr or "").strip()
            if cleaned:
                if not re.fullmatch(r"\d{4}", cleaned) or not (1950 <= int(cleaned) <= 2035):
                    raise ValueError(f"{label} must be a valid 4-digit year (1950–2035).")
        s = (self.start_date or "").strip()
        e = (self.end_date or "").strip()
        if re.fullmatch(r"\d{4}", s) and re.fullmatch(r"\d{4}", e) and int(e) < int(s):
            raise ValueError("End Year cannot be earlier than Start Year.")
        return self


_MONTH_INDEX = {
    name: idx + 1
    for idx, name in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
    )
}


def _parse_month_year(raw: str) -> tuple[int, int] | None:
    cleaned = (raw or "").strip()
    if not cleaned:
        return None
    ym = re.fullmatch(r"(\d{4})-(\d{2})", cleaned)
    if ym:
        yr, mo = int(ym.group(1)), int(ym.group(2))
        if 1 <= mo <= 12:
            return (yr, mo)
    m_yr = re.fullmatch(r"([A-Za-z]{3})\s+(\d{4})", cleaned)
    if m_yr:
        mo = _MONTH_INDEX.get(m_yr.group(1).lower())
        if mo:
            return (int(m_yr.group(2)), mo)
    return None


class ExperienceEntry(BaseModel):
    company: str = ""
    role: str = ""
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    details: str = ""
    bullets: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_date_range(self) -> "ExperienceEntry":
        start = _parse_month_year(self.start_date)
        end_raw = (self.end_date or "").strip()
        if end_raw and end_raw.lower() != "present":
            end = _parse_month_year(end_raw)
            if start and end and end < start:
                raise ValueError("End date cannot be earlier than start date.")
        return self


class InternshipEntry(BaseModel):
    company: str = ""
    role: str = ""
    location: str = ""
    duration: str = ""
    details: str = ""
    bullets: List[str] = Field(default_factory=list)


class ProjectEntry(BaseModel):
    name: str = ""
    tech_stack: str = ""
    link: str = ""
    duration: str = ""
    details: str = ""
    bullets: List[str] = Field(default_factory=list)

    @field_validator("link")
    @classmethod
    def validate_project_link(cls, v: str) -> str:
        return _validate_resume_url(v)


class CertificationEntry(BaseModel):
    name: str = ""
    issuer: str = ""
    year: str = ""

    @field_validator("year")
    @classmethod
    def validate_cert_year(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if cleaned and (not re.fullmatch(r"\d{4}", cleaned) or not (1950 <= int(cleaned) <= 2035)):
            raise ValueError("Certification year must be a valid 4-digit year (1950–2035).")
        return cleaned


class AchievementEntry(BaseModel):
    title: str = ""
    description: str = ""


class SkillGroup(BaseModel):
    category: str
    items: List[str] = Field(default_factory=list)


class BuilderPersonalInfo(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=160)
    target_role: str = ""
    email: str = Field(..., min_length=3, max_length=200)
    phone: str = ""
    location: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""
    summary_notes: str = ""

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return str(_EMAIL_ADAPTER.validate_python((v or "").strip()))

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            return ""
        return validate_registration_phone(cleaned) or ""

    @field_validator("linkedin_url")
    @classmethod
    def validate_linkedin(cls, v: str) -> str:
        return _validate_resume_url(v, required_host="linkedin.com")

    @field_validator("github_url")
    @classmethod
    def validate_github(cls, v: str) -> str:
        return _validate_resume_url(v, required_host="github.com")

    @field_validator("portfolio_url")
    @classmethod
    def validate_portfolio(cls, v: str) -> str:
        return _validate_resume_url(v)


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
