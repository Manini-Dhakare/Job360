"""Unit tests for signup welcome email and inbox-friendly match email delivery."""
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.modules.auth.notifications import (
    _resolve_company_apply_url,
    send_best_match_email,
    send_welcome_email,
)
from app.modules.auth.schemas import UserRegisterRequest
from app.modules.auth.service import AuthService


@pytest.mark.asyncio
async def test_send_welcome_email_uses_clean_transactional_content():
    captured = {}

    def fake_smtp(to_email, subject, body_text, body_html=None, ics_content=None):
        captured["to"] = to_email
        captured["subject"] = subject
        captured["text"] = body_text
        captured["html"] = body_html

    with (
        patch("app.modules.auth.notifications.settings.SMTP_HOST", "smtp.gmail.com"),
        patch("app.modules.auth.notifications.settings.SMTP_USER", "sender@gmail.com"),
        patch("app.modules.auth.notifications.settings.SMTP_PASSWORD", "app-pass"),
        patch("app.modules.auth.notifications._send_smtp_sync", side_effect=fake_smtp),
    ):
        ok = await send_welcome_email("newuser@gmail.com", "Aarav")

    assert ok is True
    assert captured["to"] == "newuser@gmail.com"
    assert captured["subject"] == "Welcome to Job360, Aarav"
    assert "5 free AI credits" in captured["text"]
    assert "Apply Now" not in captured["html"]
    assert "http" not in captured["html"]


@pytest.mark.asyncio
async def test_register_user_sends_company_apply_email():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_maker() as db:
        payload = UserRegisterRequest(
            email="fresh.user@gmail.com",
            password="Password123!",
            confirm_password="Password123!",
            full_name="Fresh User",
        )
        with (
            patch(
                "app.modules.auth.service.send_best_match_email",
                new=AsyncMock(return_value=True),
            ) as mock_alert,
        ):
            data = await AuthService.register_user(db, payload)

    mock_alert.assert_awaited_once()
    assert mock_alert.call_args.kwargs["to_email"] == "fresh.user@gmail.com"
    assert mock_alert.call_args.kwargs["candidate_name"] == "Fresh User"
    assert mock_alert.call_args.kwargs["include_walkin_ics"] is False
    assert mock_alert.call_args.kwargs["alert_kind"] == "match"
    assert data["user"]["email"] == "fresh.user@gmail.com"
    assert data["user"]["credits"] == 5


@pytest.mark.asyncio
async def test_send_best_match_email_caps_to_three_includes_company_apply_and_walkin_ics():
    captured = {}

    def fake_smtp(to_email, subject, body_text, body_html=None, ics_content=None):
        captured["subject"] = subject
        captured["text"] = body_text
        captured["html"] = body_html
        captured["ics"] = ics_content

    jobs = [
        {
            "title": "Backend Engineer",
            "company_name": "Razorpay",
            "location": "Bengaluru, India",
            "best_match_score": 92,
            "source_url": "https://www.naukri.com/razorpay-jobs",
        },
        {
            "title": "Software Engineer",
            "company_name": "Stripe",
            "location": "Bengaluru, India",
            "best_match_score": 88,
            "source_url": "https://stripe.com/jobs/search?query=Backend+Engineer",
        },
        {
            "title": "Full Stack Engineer",
            "company_name": "Swiggy",
            "location": "Remote",
            "best_match_score": 85,
            "source_url": "https://careers.swiggy.com/",
        },
        {
            "title": "Extra Role 4",
            "company_name": "OtherCo",
            "location": "India",
            "best_match_score": 80,
            "source_url": "https://other.example.com/job",
        },
    ]

    with (
        patch("app.modules.auth.notifications.settings.SMTP_HOST", "smtp.gmail.com"),
        patch("app.modules.auth.notifications.settings.SMTP_USER", "sender@gmail.com"),
        patch("app.modules.auth.notifications.settings.SMTP_PASSWORD", "app-pass"),
        patch("app.modules.auth.notifications._send_smtp_sync", side_effect=fake_smtp),
    ):
        ok = await send_best_match_email(
            "user@gmail.com", "Riya", top_jobs=jobs, include_walkin_ics=True, alert_kind="match"
        )

    assert ok is True
    assert "Razorpay" in captured["subject"]
    assert "92% Match" in captured["html"]
    assert "View jobs" in captured["html"]
    # Apply Now opens Job360 explore page first so the user can review and apply there
    assert "http://localhost:3000/explore" in captured["html"]
    # Capped to top 3 jobs
    assert "Extra Role 4" not in captured["html"]
    # A normal job alert must not pretend to be a walk-in calendar invite
    assert captured["ics"] is None

    walkin_jobs = [
        {
            "title": "Walk-in Drive: Systems Engineer",
            "company_name": "Infosys",
            "location": "Hyderabad, India",
            "description": "Walk-in interview drive this week. Direct interview.",
            "best_match_score": 90,
            "source_url": "https://www.naukri.com/infosys-walkin-jobs",
        }
    ]
    with (
        patch("app.modules.auth.notifications.settings.SMTP_HOST", "smtp.gmail.com"),
        patch("app.modules.auth.notifications.settings.SMTP_USER", "sender@gmail.com"),
        patch("app.modules.auth.notifications.settings.SMTP_PASSWORD", "app-pass"),
        patch("app.modules.auth.notifications._send_smtp_sync", side_effect=fake_smtp),
    ):
        ok = await send_best_match_email(
            "user@gmail.com",
            "Riya",
            top_jobs=walkin_jobs,
            include_walkin_ics=True,
            alert_kind="walkin",
        )

    assert ok is True
    assert captured["subject"].startswith("Walk-in:")
    assert "http://localhost:3000/explore" in captured["html"]
    assert "View jobs" in captured["html"]
    assert captured["ics"] is not None
    assert "Walk-in interview | Walk-in Drive: Systems Engineer in Hyderabad, India" in captured["ics"]


def test_resolve_company_apply_url_prefers_company_website():
    assert _resolve_company_apply_url(
        {"company_name": "Amazon", "title": "SDE 1", "source_url": "https://in.indeed.com/jobs?q=Amazon"}
    ) == "https://www.amazon.jobs/en/search?base_query=SDE+1&loc_query=India"
    # A Microsoft link stays on Microsoft, even if it is not the search template.
    assert "microsoft.com" in _resolve_company_apply_url(
        {"company_name": "Microsoft", "title": "Full-Stack AI Engineer", "source_url": "https://careers.microsoft.com/v2/global/en/home.html"}
    )
    assert _resolve_company_apply_url(
        {"company_name": "Stripe", "source_url": "https://stripe.com/jobs/search?gh_jid=8411217"}
    ) == "https://stripe.com/jobs/search?gh_jid=8411217"
    # Card says Stripe, so Apply Now must not open Microsoft even if the stored link does.
    stripe_url = _resolve_company_apply_url(
        {
            "company_name": "Stripe",
            "title": "Backend Engineer",
            "source_url": "https://jobs.careers.microsoft.com/global/en/search?q=Stripe",
        }
    )
    assert "stripe.com" in stripe_url
    assert "microsoft.com" not in stripe_url
    # Card says Infosys, so a Google/TCS link must not be opened.
    infosys_url = _resolve_company_apply_url(
        {
            "company_name": "Infosys",
            "title": "Systems Engineer",
            "source_url": "https://www.google.com/search?q=TCS+walk-in",
        }
    )
    assert "infosys.com" in infosys_url
    assert "tcs.com" not in infosys_url
    # Word-boundary check: "Motorola" must not match "ola"
    motorola_url = _resolve_company_apply_url(
        {"company_name": "Motorola Solutions", "source_url": "https://www.naukri.com/motorola-jobs"}
    )
    assert "olacabs" not in motorola_url
    assert "motorola" in motorola_url.lower()
