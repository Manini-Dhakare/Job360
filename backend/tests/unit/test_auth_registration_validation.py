"""Unit tests for signup/login email & phone validation and welcome email delivery."""
from unittest.mock import AsyncMock, patch
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db_session
from app.main import app as fastapi_app
from app.modules.auth.schemas import OtpSendRequest, UserRegisterRequest


@pytest.mark.parametrize(
    "invalid_phone",
    [
        "12",
        "+91 12",
        "+91 0000000000",
        "+91 1111111111",
        "+91 9999999999",
        "+91 1234567890",
        "+91 0123456789",
        "+91 5432109876",
        "+1 0234567890",
    ],
)
def test_register_rejects_invalid_phone_numbers(invalid_phone):
    with pytest.raises(ValidationError):
        UserRegisterRequest(
            email="candidate@example.com",
            password="Password123",
            phone=invalid_phone,
            privacy_policy_accepted=True,
        )


@pytest.mark.parametrize(
    "invalid_email",
    [
        "invalid",
        "a@b",
        "test@.com",
        "test@domain..com",
        "test@",
        "@example.com",
    ],
)
def test_register_and_otp_reject_invalid_emails(invalid_email):
    with pytest.raises(ValidationError):
        UserRegisterRequest(
            email=invalid_email,
            password="Password123",
            phone="+91 9876543210",
            privacy_policy_accepted=True,
        )
    with pytest.raises(ValidationError):
        OtpSendRequest(channel="email", identifier=invalid_email)


@pytest.mark.asyncio
async def test_register_sends_welcome_email_on_account_creation():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_db():
        async with session_factory() as session:
            yield session

    fastapi_app.dependency_overrides[get_db_session] = override_db
    mock_welcome = AsyncMock(return_value=True)

    try:
        with patch("app.modules.auth.service.send_welcome_email", new=mock_welcome):
            async with AsyncClient(
                transport=ASGITransport(app=fastapi_app), base_url="http://test"
            ) as client:
                resp = await client.post(
                    "/api/v1/auth/register",
                    json={
                        "full_name": "Alex Johnson",
                        "email": "alex.welcome@example.com",
                        "phone": "+91 9876543210",
                        "password": "Password123",
                        "confirm_password": "Password123",
                        "privacy_policy_accepted": True,
                    },
                )
                assert resp.status_code == 201
                data = resp.json()["data"]
                assert data["welcome_email_sent"] is True
                mock_welcome.assert_awaited_once()
                call_args = mock_welcome.call_args
                assert call_args.args[0] == "alex.welcome@example.com"
                assert call_args.kwargs["full_name"] == "Alex Johnson"
                assert call_args.kwargs["student_reg_id"].startswith("J360-")
    finally:
        fastapi_app.dependency_overrides.clear()
        await engine.dispose()
