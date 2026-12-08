"""Unit tests for Forgot Password OTP Sign-In (Email & Contact No)."""
from unittest.mock import AsyncMock, patch
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db_session
from app.main import app


@pytest.mark.asyncio
async def test_forgot_password_otp_email_and_phone_login():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_get_db

    sent_email_otps = []
    sent_sms_otps = []

    async def fake_send_email(to_email: str, otp: str):
        sent_email_otps.append((to_email, otp))

    async def fake_send_sms(to_phone: str, otp: str):
        sent_sms_otps.append((to_phone, otp))

    try:
        with (
            patch("app.modules.auth.service.send_otp_email", new=AsyncMock(side_effect=fake_send_email)),
            patch("app.modules.auth.service.send_otp_sms", new=AsyncMock(side_effect=fake_send_sms)),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                # 1. Register a user with email and phone
                reg_res = await client.post(
                    "/api/v1/auth/register",
                    json={
                        "full_name": "Sreeti Test",
                        "email": "sreeti.otp@example.com",
                        "phone": "+91 98765 43210",
                        "password": "Password123!",
                        "confirm_password": "Password123!",
                    },
                )
                assert reg_res.status_code == 201

                # 2. Send OTP via Email
                send_email_res = await client.post(
                    "/api/v1/auth/forgot-password/send-otp",
                    json={"channel": "email", "identifier": "sreeti.otp@example.com"},
                )
                assert send_email_res.status_code == 200
                email_data = send_email_res.json()["data"]
                assert email_data["sent"] is True
                assert email_data["channel"] == "email"
                assert "dev_otp" not in email_data
                assert len(sent_email_otps) == 1
                assert sent_email_otps[0][0] == "sreeti.otp@example.com"
                email_otp = sent_email_otps[0][1]
                assert len(email_otp) == 6

                # 3. Verify wrong OTP fails
                bad_verify = await client.post(
                    "/api/v1/auth/forgot-password/verify-otp",
                    json={
                        "channel": "email",
                        "identifier": "sreeti.otp@example.com",
                        "otp": "000000" if email_otp != "000000" else "111111",
                    },
                )
                assert bad_verify.status_code == 400

                # 4. Verify correct Email OTP signs user in
                ok_email_verify = await client.post(
                    "/api/v1/auth/forgot-password/verify-otp",
                    json={
                        "channel": "email",
                        "identifier": "sreeti.otp@example.com",
                        "otp": email_otp,
                    },
                )
                assert ok_email_verify.status_code == 200
                auth_payload = ok_email_verify.json()["data"]
                assert auth_payload["user"]["email"] == "sreeti.otp@example.com"
                assert auth_payload["access_token"]

                # 5. Send OTP via Contact No (matching last 10 digits)
                send_phone_res = await client.post(
                    "/api/v1/auth/forgot-password/send-otp",
                    json={"channel": "phone", "identifier": "9876543210"},
                )
                assert send_phone_res.status_code == 200
                phone_data = send_phone_res.json()["data"]
                assert phone_data["sent"] is True
                assert phone_data["channel"] == "phone"
                assert "dev_otp" not in phone_data
                assert len(sent_sms_otps) == 1
                phone_otp = sent_sms_otps[0][1]

                # 6. Verify Phone OTP signs user in
                ok_phone_verify = await client.post(
                    "/api/v1/auth/forgot-password/verify-otp",
                    json={
                        "channel": "phone",
                        "identifier": "9876543210",
                        "otp": phone_otp,
                    },
                )
                assert ok_phone_verify.status_code == 200
                phone_auth = ok_phone_verify.json()["data"]
                assert phone_auth["user"]["email"] == "sreeti.otp@example.com"
                assert phone_auth["access_token"]

                # 7. Unknown email/phone returns 404
                missing_res = await client.post(
                    "/api/v1/auth/forgot-password/send-otp",
                    json={"channel": "email", "identifier": "nobody@example.com"},
                )
                assert missing_res.status_code == 404
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_send_otp_email_requires_configured_provider_and_normalizes_gmail(monkeypatch):
    from fastapi import HTTPException
    from app.core.config import settings
    from app.modules.auth.notifications import _normalized_smtp_config, send_otp_email

    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "SMTP_USER", "")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
    monkeypatch.setattr(settings, "SENDGRID_API_KEY", "")

    with pytest.raises(HTTPException) as exc_info:
        await send_otp_email("user@example.com", "123456")
    assert exc_info.value.status_code == 503

    monkeypatch.setattr(settings, "SMTP_HOST", " smtp.gmail.com ")
    monkeypatch.setattr(settings, "SMTP_USER", " user@gmail.com ")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "abcd efgh ijkl mnop")
    host, port, user, password, use_tls = _normalized_smtp_config()
    assert host == "smtp.gmail.com"
    assert port == 587
    assert user == "user@gmail.com"
    assert password == "abcdefghijklmnop"
    assert use_tls is True
