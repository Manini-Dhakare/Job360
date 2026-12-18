"""Unit tests for AI-powered Resume Builder generation, DB sync, editing, and 5-template PDF export."""
import json
from unittest.mock import AsyncMock
import pytest
import pymupdf
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.modules.auth.models import User
import app.modules.profiles.models  # noqa: F401
import app.modules.resumes.models  # noqa: F401
from app.modules.resumes import builder_service as builder_mod
from app.modules.resumes.builder_service import (
    RESUME_TEMPLATES,
    ResumeBuilderService,
    render_template_pdf,
)
from app.modules.resumes.models import Resume, ResumeBuild
from app.modules.resumes.schemas import (
    AchievementEntry,
    BuilderPersonalInfo,
    CertificationEntry,
    EducationEntry,
    ExperienceEntry,
    GeneratedResumeContent,
    InternshipEntry,
    ProjectEntry,
    ResumeBuilderGenerateRequest,
    ResumeBuilderUpdateRequest,
)


def _sample_request() -> ResumeBuilderGenerateRequest:
    return ResumeBuilderGenerateRequest(
        template_id="modern-slate",
        personal=BuilderPersonalInfo(
            full_name="Aarav Sharma",
            target_role="Full-Stack Software Engineer",
            email="aarav.sharma@example.com",
            phone="+91 9876543210",
            location="Bengaluru, India",
            linkedin_url="linkedin.com/in/aarav",
            github_url="github.com/aarav",
        ),
        education=[
            EducationEntry(
                institution="IIIT Hyderabad",
                degree="B.Tech",
                field_of_study="Computer Science",
                start_date="2021",
                end_date="2025",
                score="8.9 CGPA",
            )
        ],
        skills=["Python", "FastAPI", "React", "TypeScript", "PostgreSQL", "Docker"],
        experience=[
            ExperienceEntry(
                company="NexaTech",
                role="Backend Engineer",
                location="Bengaluru",
                start_date="Jun 2024",
                end_date="Present",
                details="Built REST APIs with FastAPI and Redis caching for high-traffic dashboards",
            )
        ],
        internships=[
            InternshipEntry(
                company="CloudNova",
                role="SDE Intern",
                duration="May 2023 - Jul 2023",
                details="Implemented automated integration tests for billing microservices",
            )
        ],
        projects=[
            ProjectEntry(
                name="Job360 Copilot",
                tech_stack="Next.js, FastAPI, PostgreSQL",
                link="github.com/aarav/job360",
                details="Built semantic job matching and resume customization platform",
            )
        ],
        certifications=[
            CertificationEntry(name="AWS Cloud Practitioner", issuer="AWS", year="2024")
        ],
        achievements=[
            AchievementEntry(title="SIH Finalist", description="Top 5 among 400 national teams")
        ],
    )


def test_five_templates_render_valid_pdfs():
    req = _sample_request()
    content = builder_mod._build_deterministic_resume(req)
    assert len(RESUME_TEMPLATES) == 5

    for tpl in RESUME_TEMPLATES:
        pdf_bytes = render_template_pdf(content, tpl["id"])
        assert len(pdf_bytes) > 5000
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        assert doc.page_count >= 1
        extracted = "\n".join(page.get_text("text") for page in doc)
        assert "aarav sharma" in extracted.lower()
        assert "IIIT Hyderabad" in extracted
        assert "Job360 Copilot" in extracted
        doc.close()


@pytest.mark.asyncio
async def test_builder_generate_edit_db_persistence_and_pdf_export(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    mocked_ai = {
        "summary": "Full-Stack Software Engineer experienced in Python, FastAPI, React, and PostgreSQL.",
        "skill_groups": [
            {"category": "Languages", "items": ["Python", "TypeScript"]},
            {"category": "Frameworks & Cloud", "items": ["FastAPI", "React", "PostgreSQL", "Docker"]},
        ],
        "experience": [
            {
                "company": "NexaTech",
                "role": "Backend Engineer",
                "location": "Bengaluru",
                "start_date": "Jun 2024",
                "end_date": "Present",
                "bullets": [
                    "Engineered scalable FastAPI REST endpoints backed by Redis caching.",
                    "Collaborated across product teams to deliver low-latency analytics services.",
                ],
            }
        ],
        "internships": [
            {
                "company": "CloudNova",
                "role": "SDE Intern",
                "location": "",
                "duration": "May 2023 - Jul 2023",
                "bullets": ["Implemented automated integration test suites for billing services."],
            }
        ],
        "projects": [
            {
                "name": "Job360 Copilot",
                "tech_stack": "Next.js, FastAPI, PostgreSQL",
                "link": "github.com/aarav/job360",
                "duration": "",
                "bullets": ["Architected an end-to-end ATS resume builder and vector job matcher."],
            }
        ],
        "education": [
            {
                "institution": "IIIT Hyderabad",
                "degree": "B.Tech",
                "field_of_study": "Computer Science",
                "location": "",
                "start_date": "2021",
                "end_date": "2025",
                "score": "8.9 CGPA",
                "highlights": "",
            }
        ],
        "certifications": [{"name": "AWS Cloud Practitioner", "issuer": "AWS", "year": "2024"}],
        "achievements": [{"title": "SIH Finalist", "description": "Top 5 among 400 national teams"}],
    }
    monkeypatch.setattr(
        builder_mod,
        "generate_groq_completion",
        AsyncMock(return_value=json.dumps(mocked_ai)),
    )

    async with session_maker() as db:
        user = User(email="aarav.builder@example.com", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        created = await ResumeBuilderService.generate_and_save(db, user, _sample_request())
        assert created["provider"] == "groq-free"
        assert created["template_id"] == "modern-slate"
        assert created["resume_id"] is not None
        assert created["ats_score"] is not None

        build_row = (await db.execute(select(ResumeBuild))).scalar_one()
        resume_row = (await db.execute(select(Resume))).scalar_one()
        assert resume_row.is_primary is True
        assert "Engineered scalable FastAPI REST endpoints" in (resume_row.raw_text or "")

        # Edit generated summary and switch template to consulting-clean
        edited_content = GeneratedResumeContent(**created["generated_data"])
        edited_content.summary = "Updated summary focusing on distributed systems and AI engineering."
        updated = await ResumeBuilderService.update_build(
            db,
            user,
            str(build_row.build_id),
            ResumeBuilderUpdateRequest(
                template_id="consulting-clean",
                generated_data=edited_content,
            ),
        )
        assert updated["template_id"] == "consulting-clean"
        assert "Updated summary focusing on distributed systems" in updated["generated_data"]["summary"]

        pdf_bytes, filename = await ResumeBuilderService.export_pdf(
            db, user, str(build_row.build_id), template_override="sidebar-pro"
        )
        assert filename.endswith(".pdf")
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        assert "Updated summary focusing on distributed systems" in doc[0].get_text("text")
        doc.close()

    await engine.dispose()
