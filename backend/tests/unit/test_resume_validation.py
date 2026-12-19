"""Unit tests for Resume Studio Pydantic validation rules."""
import pytest
from pydantic import ValidationError

from app.modules.resumes.schemas import BuilderPersonalInfo, EducationEntry, ProjectEntry


def test_resume_personal_rejects_invalid_phone_email_and_urls():
    with pytest.raises(ValidationError):
        BuilderPersonalInfo(full_name="Aarav", email="bad-email", phone="+91 9876543210")

    with pytest.raises(ValidationError):
        BuilderPersonalInfo(full_name="Aarav", email="aarav@example.com", phone="12345")

    with pytest.raises(ValidationError):
        BuilderPersonalInfo(full_name="Aarav", email="aarav@example.com", phone="+91 0000000000")

    with pytest.raises(ValidationError):
        BuilderPersonalInfo(
            full_name="Aarav",
            email="aarav@example.com",
            phone="+91 9876543210",
            linkedin_url="not-a-linkedin-url",
        )

    with pytest.raises(ValidationError):
        BuilderPersonalInfo(
            full_name="Aarav",
            email="aarav@example.com",
            phone="+91 9876543210",
            github_url="example.com/aarav",
        )

    with pytest.raises(ValidationError):
        BuilderPersonalInfo(
            full_name="Aarav",
            email="aarav@example.com",
            phone="+91 9876543210",
            portfolio_url="javascript:alert(1)",
        )

    ok = BuilderPersonalInfo(
        full_name="Aarav",
        email="aarav@example.com",
        phone="+91 9876543210",
        linkedin_url="linkedin.com/in/aarav",
        github_url="github.com/aarav",
        portfolio_url="https://aarav.dev",
    )
    assert ok.phone == "+91 9876543210"


def test_resume_education_rejects_invalid_fields_and_year_ranges():
    with pytest.raises(ValidationError):
        EducationEntry(institution="123456")

    with pytest.raises(ValidationError):
        EducationEntry(degree="123")

    with pytest.raises(ValidationError):
        EducationEntry(field_of_study="456")

    with pytest.raises(ValidationError):
        EducationEntry(score="abc")

    with pytest.raises(ValidationError):
        EducationEntry(score="11.5 / 10")

    with pytest.raises(ValidationError):
        EducationEntry(start_date="abcd")

    with pytest.raises(ValidationError):
        EducationEntry(start_date="2025", end_date="2021")

    ok = EducationEntry(
        institution="IIIT Hyderabad",
        degree="B.Tech",
        field_of_study="Computer Science",
        score="8.9 / 10",
        start_date="2021",
        end_date="2025",
    )
    assert ok.start_date == "2021"
    assert ok.end_date == "2025"


def test_resume_project_rejects_invalid_link():
    with pytest.raises(ValidationError):
        ProjectEntry(name="Test", link="not a url")

    ok = ProjectEntry(name="Test", link="github.com/aarav/test")
    assert ok.link == "github.com/aarav/test"
