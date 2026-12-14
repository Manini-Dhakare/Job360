"""Unit tests for profile mobile number validation (10 digits only)."""
import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db_session
from app.core.security import get_current_user
from app.main import app as fastapi_app
from app.modules.auth.models import User
from app.modules.auth.schemas import UserRegisterRequest
from app.modules.billing.models import Credit, CreditTransaction  # noqa: F401
from app.modules.profiles.models import Profile  # noqa: F401
from app.modules.profiles.schemas import ProfileUpdateRequest


@pytest.mark.parametrize(
    "phone_input,expected",
    [
        ("9876543210", "9876543210"),
        ("0123456789", "0123456789"),
        (" 9876543210 ", "9876543210"),
        ("+91 9876543210", "+91 9876543210"),
        ("+1 2025550123", "+1 2025550123"),
        ("+44 7911123456", "+44 7911123456"),
        ("+1684 1234567890", "+1684 1234567890"),
        ("  +91   9876543210  ", "+91 9876543210"),
        ("", ""),
        ("   ", ""),
        (None, None),
    ],
)
def test_profile_update_accepts_valid_phone_or_empty(phone_input, expected):
    payload = ProfileUpdateRequest(phone=phone_input)
    assert payload.phone == expected


@pytest.mark.parametrize(
    "invalid_phone",
    [
        "12345",
        "987654321",
        "98765432101",
        "919876543210",
        "+919876543210",
        "+91 98765432101",
        "+91 12345",
        "+0 9876543210",
        "+99999 9876543210",
        "+91 98765abcde",
        "+91 98765-43210",
        "98765 43210",
        "987-654-3210",
        "(987)654321",
        "98765abc10",
        "abcdefghij",
        "987654321@",
        "987654321.",
        "١٢٣٤٥٦٧٨٩٠",
    ],
)
def test_profile_update_rejects_invalid_phone(invalid_phone):
    with pytest.raises(ValidationError) as exc_info:
        ProfileUpdateRequest(phone=invalid_phone)
    assert "10 digits" in str(exc_info.value)


@pytest.mark.asyncio
async def test_put_profile_me_enforces_10_digit_mobile_number():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    user_id = uuid.uuid4()

    async with session_factory() as seed_session:
        seed_session.add(
            User(
                user_id=user_id,
                email="candidate@example.com",
                password_hash="hashed",
            )
        )
        await seed_session.commit()

    async def override_db():
        async with session_factory() as session:
            yield session

    async def override_user():
        async with session_factory() as session:
            user = await session.get(User, user_id)
            return user

    fastapi_app.dependency_overrides[get_db_session] = override_db
    fastapi_app.dependency_overrides[get_current_user] = override_user

    try:
        async with AsyncClient(
            transport=ASGITransport(app=fastapi_app), base_url="http://test"
        ) as client:
            for bad_phone in (
                "12345678901",
                "98765abcde",
                "+91 98765432101",
                "+91 98765-43210",
                "12345",
                "98765@4321",
            ):
                resp = await client.put("/api/v1/profiles/me", json={"phone": bad_phone})
                assert resp.status_code == 422

            ok_resp = await client.put("/api/v1/profiles/me", json={"phone": "+91 9876543210"})
            assert ok_resp.status_code == 200
            assert ok_resp.json()["data"]["phone"] == "+91 9876543210"
    finally:
        fastapi_app.dependency_overrides.clear()
        await engine.dispose()


def test_register_schema_requires_privacy_policy_and_valid_phone():
    with pytest.raises(ValidationError):
        UserRegisterRequest(
            email="new@example.com",
            password="Password123",
            phone="+91 9876543210",
            privacy_policy_accepted=False,
        )

    with pytest.raises(ValidationError):
        UserRegisterRequest(
            email="new@example.com",
            password="Password123",
            phone="+91 98765abcde",
            privacy_policy_accepted=True,
        )

    ok = UserRegisterRequest(
        email="new@example.com",
        password="Password123",
        full_name="Alex Johnson",
        phone="+91 9876543210",
        privacy_policy_accepted=True,
        employer_discoverable=True,
    )
    assert ok.phone == "+91 9876543210"
    assert ok.privacy_policy_accepted is True
    assert ok.employer_discoverable is True


@pytest.mark.asyncio
async def test_register_endpoint_saves_phone_and_privacy_preferences():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_db():
        async with session_factory() as session:
            yield session

    fastapi_app.dependency_overrides[get_db_session] = override_db

    try:
        async with AsyncClient(
            transport=ASGITransport(app=fastapi_app), base_url="http://test"
        ) as client:
            no_policy = await client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Alex Johnson",
                    "email": "alex@example.com",
                    "phone": "+91 9876543210",
                    "password": "Password123",
                    "privacy_policy_accepted": False,
                },
            )
            assert no_policy.status_code == 422

            bad_phone = await client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Alex Johnson",
                    "email": "alex@example.com",
                    "phone": "+91 98765432101",
                    "password": "Password123",
                    "privacy_policy_accepted": True,
                },
            )
            assert bad_phone.status_code == 422

            ok_resp = await client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Alex Johnson",
                    "email": "alex@example.com",
                    "phone": "+91 9876543210",
                    "password": "Password123",
                    "confirm_password": "Password123",
                    "privacy_policy_accepted": True,
                    "employer_discoverable": True,
                },
            )
            assert ok_resp.status_code == 201
            user_data = ok_resp.json()["data"]["user"]
            assert user_data["full_name"] == "Alex Johnson"
            assert user_data["phone"] == "+91 9876543210"
            assert user_data["privacy_policy_accepted"] is True
            assert user_data["employer_discoverable"] is True
    finally:
        fastapi_app.dependency_overrides.clear()
        await engine.dispose()
