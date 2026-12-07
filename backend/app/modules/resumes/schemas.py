"""Pydantic v2 Schemas for the AI Resume Builder."""
from typing import List, Optional
from pydantic import BaseModel, Field


class EducationEntry(BaseModel):
    institution: str = ""
    degree: str = ""
    field_of_study: str = ""
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    score: str = ""
    highlights: str = ""


class ExperienceEntry(BaseModel):
    company: str = ""
    role: str = ""
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    details: str = ""
    bullets: List[str] = Field(default_factory=list)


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


class CertificationEntry(BaseModel):
    name: str = ""
    issuer: str = ""
    year: str = ""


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
