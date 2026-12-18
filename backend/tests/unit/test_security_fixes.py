"""Comprehensive security edge-case tests for Privilege Escalation, IDOR, Data Exposure, File Handling, Token Leakage, XSS, and SQLi."""
import io
import logging
from pathlib import Path
import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.common.validators import (
    read_upload_bounded,
    sanitize_upload_filename,
    validate_audio_upload,
    validate_document_magic_bytes,
    validate_http_url,
)
from app.core.config import Settings, settings
from app.core.database import Base, get_db_session
from app.core.security import create_access_token, create_refresh_token, get_password_hash
from app.main import app as fastapi_app
from app.modules.agent.models import ReferrerContact
from app.modules.agent.schemas import ContactCreateRequest, OutreachCreateRequest
from app.modules.auth.models import User
from app.modules.auth.notifications import send_otp_sms
from app.modules.customizer.models import CustomizedResume
from app.modules.customizer.router import (
    CustomJobCreateRequest,
    _render_layout_pdf_response,
    _spans_to_html,
)
from app.modules.jobs.models import Job
from app.modules.mock_interview.service import MockInterviewService
from app.modules.profiles.models import Profile
from app.modules.profiles.schemas import ProfileUpdateRequest
from app.modules.resumes.models import Resume
from app.modules.resumes.service import parse_resume_bytes
from fastapi import HTTPException


class _ChunkedFakeUpload:
    def __init__(self, filename: str, data: bytes, content_type: str = "application/octet-stream"):
        self.filename = filename
        self.content_type = content_type
        self._buf = io.BytesIO(data)

    async def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)


async def _setup_test_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, session_maker


@pytest.mark.asyncio
async def test_privilege_escalation_and_admin_rbac():
    engine, session_maker = await _setup_test_db()

    async def override_get_db():
        async with session_maker() as db:
            yield db

    prev_db = fastapi_app.dependency_overrides.get(get_db_session)
    fastapi_app.dependency_overrides[get_db_session] = override_get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            # 1. Attempting to register with role=ADMIN must still provision CANDIDATE
            reg = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "escalate@example.com",
                    "password": "Password123!",
                    "phone": "+91 9876543210",
                    "privacy_policy_accepted": True,
                    "role": "ADMIN",
                },
            )
            assert reg.status_code == 201
            reg_data = reg.json()["data"]
            assert reg_data["user"]["role"] == "CANDIDATE"
            cand_token = reg_data["access_token"]

            # 2. Admin routes reject unauthenticated (401) and CANDIDATE (403)
            async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as anon_client:
                for path in (
                    "/api/v1/admin/dashboard/overview",
                    "/api/v1/admin/students",
                    "/api/v1/admin/sources/health",
                ):
                    unauth = await anon_client.get(path)
                    assert unauth.status_code == 401
                    cand = await anon_client.get(path, headers={"Authorization": f"Bearer {cand_token}"})
                    assert cand.status_code == 403

                for path in ("/api/v1/admin/credits/adjust", "/api/v1/admin/sources/trigger"):
                    unauth = await anon_client.post(path)
                    assert unauth.status_code == 401
                    cand = await anon_client.post(path, headers={"Authorization": f"Bearer {cand_token}"})
                    assert cand.status_code == 403

                # 3. Billing checkout and cover-letter require authentication
                assert (await anon_client.post("/api/v1/billing/checkout")).status_code == 401
                assert (await anon_client.post("/api/v1/resumes/cover-letter")).status_code == 401
                billing_cand = await anon_client.post(
                    "/api/v1/billing/checkout",
                    headers={"Authorization": f"Bearer {cand_token}"},
                )
                assert billing_cand.status_code not in (401, 403)
                assert (
                    await anon_client.post("/api/v1/resumes/cover-letter", headers={"Authorization": f"Bearer {cand_token}"})
                ).status_code == 200

            # 4. Seeded ADMIN user can access admin endpoints
            async with session_maker() as db:
                admin = User(
                    email="realadmin@example.com",
                    password_hash=get_password_hash("AdminPass123!"),
                    role="ADMIN",
                    status="ACTIVE",
                )
                db.add(admin)
                await db.commit()
                await db.refresh(admin)
                admin_token = create_access_token(str(admin.user_id), token_version=admin.token_version)

            ok = await client.get("/api/v1/admin/dashboard/overview", headers={"Authorization": f"Bearer {admin_token}"})
            assert ok.status_code == 200
    finally:
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()


@pytest.mark.asyncio
async def test_customizer_idor_and_private_custom_job_isolation():
    engine, session_maker = await _setup_test_db()

    async def override_get_db():
        async with session_maker() as db:
            yield db

    prev_db = fastapi_app.dependency_overrides.get(get_db_session)
    fastapi_app.dependency_overrides[get_db_session] = override_get_db

    try:
        async with session_maker() as db:
            user_a = User(email="alice@example.com", password_hash="x", role="CANDIDATE", status="ACTIVE")
            user_b = User(email="bob@example.com", password_hash="x", role="CANDIDATE", status="ACTIVE")
            db.add_all([user_a, user_b])
            await db.flush()

            prof_a = Profile(user_id=user_a.user_id, headline="Alice Dev", target_role="Backend Engineer")
            prof_b = Profile(user_id=user_b.user_id, headline="Bob Dev", target_role="Backend Engineer")
            db.add_all([prof_a, prof_b])
            await db.flush()

            res_a = Resume(
                profile_id=prof_a.profile_id,
                title="Alice CV",
                file_url="nonexistent_alice.pdf",
                raw_text="Alice Python FastAPI PostgreSQL",
                parsed_json={"skills": ["Python", "FastAPI"], "bullets": ["Built APIs"]},
                is_primary=True,
            )
            db.add(res_a)
            await db.flush()

            cust_a = CustomizedResume(
                resume_id=res_a.resume_id,
                job_id=uuid.uuid4(),
                customized_bullets=["Built APIs"],
                added_skills=["Docker"],
            )
            contact_a = ReferrerContact(
                user_id=user_a.user_id,
                name="Alice Contact",
                company="Stripe",
                category="Employee",
            )
            db.add_all([cust_a, contact_a])
            await db.commit()
            await db.refresh(cust_a)
            await db.refresh(contact_a)

            token_a = create_access_token(str(user_a.user_id), token_version=1)
            token_b = create_access_token(str(user_b.user_id), token_version=1)
            cust_id_a = str(cust_a.cust_id)
            contact_id_a = str(contact_a.contact_id)

        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            headers_a = {"Authorization": f"Bearer {token_a}"}
            headers_b = {"Authorization": f"Bearer {token_b}"}

            # Malformed UUID returns 400
            bad_pdf = await client.post(
                "/api/v1/resumes/customized/not-a-uuid/download-pdf",
                json={},
                headers=headers_b,
            )
            assert bad_pdf.status_code == 400

            # Bob cannot access/modify/download Alice's CustomizedResume on any of the 5 endpoints
            assert (
                await client.post(
                    f"/api/v1/resumes/customized/{cust_id_a}/tweak",
                    json={"prompt": "hack", "skills": [], "bullets": []},
                    headers=headers_b,
                )
            ).status_code == 404
            assert (
                await client.post(
                    f"/api/v1/resumes/customized/{cust_id_a}/rescore",
                    json={"skills": [], "bullets": []},
                    headers=headers_b,
                )
            ).status_code == 404
            assert (
                await client.get(f"/api/v1/resumes/customized/{cust_id_a}/download", headers=headers_b)
            ).status_code == 404
            assert (
                await client.post(
                    f"/api/v1/resumes/customized/{cust_id_a}/download-pdf",
                    json={"raw_text": "test"},
                    headers=headers_b,
                )
            ).status_code == 404
            assert (
                await client.post(
                    f"/api/v1/resumes/customized/{cust_id_a}/download",
                    json={"raw_text": "test"},
                    headers=headers_b,
                )
            ).status_code == 404

            # Alice still accesses her own customized resume
            assert (
                await client.post(
                    f"/api/v1/resumes/customized/{cust_id_a}/download-pdf",
                    json={"raw_text": "Alice Python FastAPI"},
                    headers=headers_a,
                )
            ).status_code == 200

            # Alice creates a private custom job; Bob must NOT see it anywhere
            cj = await client.post(
                "/api/v1/resumes/customizer/jobs",
                json={
                    "title": "Secret Principal Role",
                    "company_name": "StealthCorp",
                    "description": "Confidential stealth product architecture",
                    "required_skills": ["Python"],
                },
                headers=headers_a,
            )
            assert cj.status_code == 201
            secret_job_id = cj.json()["data"]["job_id"]

            alice_cj = await client.get("/api/v1/resumes/customizer/jobs", headers=headers_a)
            bob_cj = await client.get("/api/v1/resumes/customizer/jobs", headers=headers_b)
            assert any(j["job_id"] == secret_job_id for j in alice_cj.json()["data"])
            assert all(j["job_id"] != secret_job_id for j in bob_cj.json()["data"])

            bob_detail = await client.get(f"/api/v1/jobs/{secret_job_id}", headers=headers_b)
            assert bob_detail.status_code == 404
            alice_detail = await client.get(f"/api/v1/jobs/{secret_job_id}", headers=headers_a)
            assert alice_detail.status_code == 200

            bob_search = await client.get(
                "/api/v1/jobs/search?query=StealthCorp&india_only=false&match_roles=false",
                headers=headers_b,
            )
            assert all(j["job_id"] != secret_job_id for j in bob_search.json()["data"]["jobs"])

            # Bob cannot attach Alice's contact_id or secret job_id in agent outreach log
            bad_outreach = await client.post(
                "/api/v1/agent/outreach",
                json={
                    "contact_id": contact_id_a,
                    "company": "Stripe",
                    "role": "SWE",
                    "message_body": "Hi",
                },
                headers=headers_b,
            )
            assert bad_outreach.status_code == 404
            bad_job_outreach = await client.post(
                "/api/v1/agent/outreach",
                json={
                    "job_id": secret_job_id,
                    "company": "StealthCorp",
                    "role": "SWE",
                    "message_body": "Hi",
                },
                headers=headers_b,
            )
            assert bad_job_outreach.status_code == 404
    finally:
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()


@pytest.mark.asyncio
async def test_token_revocation_on_logout_and_password_reset_and_refresh_rotation():
    assert settings.ACCESS_TOKEN_EXPIRE_MINUTES == 15

    engine, session_maker = await _setup_test_db()

    async def override_get_db():
        async with session_maker() as db:
            yield db

    prev_db = fastapi_app.dependency_overrides.get(get_db_session)
    fastapi_app.dependency_overrides[get_db_session] = override_get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            reg = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "tokentest@example.com",
                    "password": "Password123!",
                    "phone": "+91 9876500001",
                    "privacy_policy_accepted": True,
                },
            )
            assert reg.status_code == 201
            access_1 = reg.json()["data"]["access_token"]
            refresh_1 = reg.json()["data"]["refresh_token"]

            # Refresh rotates refresh token and returns new access token
            ref = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
            assert ref.status_code == 200
            assert ref.json()["data"]["access_token"]
            assert ref.json()["data"]["refresh_token"]

            # Logout revokes tokens server-side
            out = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {access_1}"})
            assert out.status_code == 200

            assert (
                await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_1}"})
            ).status_code == 401
            assert (
                await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
            ).status_code == 401

            # Login again, reset password -> old tokens must also be revoked
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": "tokentest@example.com", "password": "Password123!"},
            )
            assert login.status_code == 200
            access_2 = login.json()["data"]["access_token"]
            refresh_2 = login.json()["data"]["refresh_token"]

            rst = await client.post(
                "/api/v1/auth/reset-password",
                json={
                    "current_password": "Password123!",
                    "new_password": "NewPassword456!",
                    "confirm_password": "NewPassword456!",
                },
                headers={"Authorization": f"Bearer {access_2}"},
            )
            assert rst.status_code == 200

            assert (
                await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_2}"})
            ).status_code == 401
            assert (
                await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
            ).status_code == 401
    finally:
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()


@pytest.mark.asyncio
async def test_data_exposure_prod_secret_guard_and_sms_otp_logging(monkeypatch, caplog):
    # Production guard rejects default or short JWT secret
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            JWT_SECRET_KEY="development_secret_key_needs_override_in_production",
        )
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ENVIRONMENT="production", JWT_SECRET_KEY="too_short")
    prod_ok = Settings(_env_file=None, ENVIRONMENT="production", DEBUG=False, JWT_SECRET_KEY="X" * 40)
    assert prod_ok.ENVIRONMENT == "production"

    # Unconfigured SMS OTP fails closed (503) and never logs plaintext OTP
    monkeypatch.setattr(settings, "TWILIO_ACCOUNT_SID", "")
    monkeypatch.setattr(settings, "TWILIO_AUTH_TOKEN", "")
    monkeypatch.setattr(settings, "TWILIO_FROM_NUMBER", "")
    monkeypatch.setattr(settings, "FAST2SMS_API_KEY", "")
    with caplog.at_level(logging.WARNING, logger="job360"):
        with pytest.raises(HTTPException) as exc:
            await send_otp_sms("+91 9876543210", "654321")
    assert exc.value.status_code == 503
    assert "654321" not in caplog.text

    # .dockerignore files exist and block .env / *.db / .venv
    backend_dockerignore = Path(__file__).resolve().parents[2] / ".dockerignore"
    assert backend_dockerignore.exists()
    di_text = backend_dockerignore.read_text(encoding="utf-8")
    assert ".env" in di_text and "*.db" in di_text and ".venv/" in di_text


@pytest.mark.asyncio
async def test_insecure_file_handling_bounds_magic_bytes_and_filename_sanitization():
    # Filename sanitization
    assert sanitize_upload_filename("../../etc/passwd\x00.pdf") == "passwd.pdf"
    assert sanitize_upload_filename("..", default="fallback.pdf") == "fallback.pdf"

    # Bounded streaming upload aborts on overshoot
    oversized = _ChunkedFakeUpload("big.pdf", b"%PDF-" + b"A" * 2048)
    with pytest.raises(HTTPException) as exc:
        await read_upload_bounded(oversized, max_bytes=1024, label="Test upload")
    assert exc.value.status_code == 413

    # Magic-byte validation rejects disguised PDF/DOCX
    with pytest.raises(HTTPException) as exc_pdf:
        validate_document_magic_bytes(".pdf", b"MZ-not-a-pdf")
    assert exc_pdf.value.status_code == 400
    with pytest.raises(HTTPException) as exc_docx:
        validate_document_magic_bytes(".docx", b"<script>alert(1)</script>")
    assert exc_docx.value.status_code == 400

    # Corrupt PDF returns 422 instead of 500
    with pytest.raises(HTTPException) as exc_corrupt:
        parse_resume_bytes("corrupt.pdf", b"%PDF-1.4\ncorrupt-payload")
    assert exc_corrupt.value.status_code == 422

    # MockInterviewService.parse_document rejects disguised PDF with 400
    with pytest.raises(HTTPException) as exc_mi:
        await MockInterviewService.parse_document(_ChunkedFakeUpload("evil.pdf", b"#!/bin/sh\nrm -rf /"))
    assert exc_mi.value.status_code == 400

    # Audio validation rejects non-audio extensions and invalid Content-Type
    assert validate_audio_upload("clip.webm", "audio/webm;codecs=opus") == "clip.webm"
    with pytest.raises(HTTPException) as exc_aud:
        validate_audio_upload("shell.sh", "text/plain")
    assert exc_aud.value.status_code == 400
    with pytest.raises(HTTPException) as exc_ct:
        validate_audio_upload("clip.mp3", "text/html")
    assert exc_ct.value.status_code == 400


@pytest.mark.asyncio
async def test_xss_url_validation_and_pdf_style_sanitization_and_sqli_safety():
    # Unsafe URL schemes rejected on all external URL Pydantic models
    for bad_url in ("javascript:alert(1)", "data:text/html,<script>", "vbscript:msgbox(1)", "https://evil.com\r\nX: y"):
        with pytest.raises(ValidationError):
            CustomJobCreateRequest(title="SWE", company_name="Acme", source_url=bad_url)
        with pytest.raises(ValidationError):
            ProfileUpdateRequest(linkedin_url=bad_url)
        with pytest.raises(ValidationError):
            ContactCreateRequest(name="A", company="B", linkedin_url=bad_url)
        with pytest.raises(ValidationError):
            OutreachCreateRequest(company="B", role="R", message_body="hi", recipient_linkedin=bad_url)

    assert validate_http_url("www.linkedin.com/in/test") == "https://www.linkedin.com/in/test"
    assert validate_http_url("https://example.com/jobs/1") == "https://example.com/jobs/1"

    # PyMuPDF Story span & heading style sanitization blocks injection
    malicious_spans = [
        {
            "text": "<img src=x onerror=alert(1)>",
            "size": "12;background:url(evil)",
            "color": '#000"><script>alert(1)</script><span style="',
            "bold": True,
        }
    ]
    safe_html = _spans_to_html(malicious_spans)
    assert "<script>" not in safe_html
    assert "&lt;img src=x onerror=alert(1)&gt;" in safe_html
    assert "color:#000000" in safe_html
    assert "font-size:9.5pt" in safe_html

    pdf_resp = _render_layout_pdf_response(
        cust_id="12345678-1234-1234-1234-123456789012",
        layout_rows=[
            {
                "align": "left",
                "is_heading": True,
                "indent": "invalid",
                "gap_top": "999",
                "spans": malicious_spans,
            }
        ],
        raw_text="",
    )
    assert pdf_resp.media_type == "application/pdf"

    # SQL Injection probe in login & job search fails safely without SQL errors
    engine, session_maker = await _setup_test_db()

    async def override_get_db():
        async with session_maker() as db:
            yield db

    prev_db = fastapi_app.dependency_overrides.get(get_db_session)
    fastapi_app.dependency_overrides[get_db_session] = override_get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            sqli_login = await client.post(
                "/api/v1/auth/login",
                json={"email": "admin@example.com", "password": "' OR '1'='1"},
            )
            assert sqli_login.status_code == 401

            async with session_maker() as db:
                u = User(email="sqli@example.com", password_hash="x", role="CANDIDATE", status="ACTIVE")
                db.add(u)
                await db.commit()
                await db.refresh(u)
                tok = create_access_token(str(u.user_id), token_version=1)

            sqli_search = await client.get(
                "/api/v1/jobs/search?query=' OR 1=1; DROP TABLE users;--&india_only=false&match_roles=false",
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert sqli_search.status_code == 200
    finally:
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()
