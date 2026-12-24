"""Unit tests for LWD candidate consent and allowContactUnlock synchronization."""
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.modules.admin.models import CandidatePrivacy
from app.modules.auth.models import User
from app.modules.lwd.service import (
    fetch_eligible_candidates,
    sync_candidate_privacy_consent,
)
from app.modules.profiles.models import Profile
from app.modules.profiles.schemas import ProfileUpdateRequest
from app.modules.profiles.service import ProfileService


@pytest.mark.asyncio
async def test_consent_sync_and_allow_contact_unlock():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        user = User(
            student_reg_id="J360-001",
            email="alex.lwd@example.com",
            password_hash="hashed",
            role="CANDIDATE",
            status="ACTIVE",
        )
        db.add(user)
        await db.flush()
        db.add(
            Profile(
                user_id=user.user_id,
                full_name="Alex Johnson",
                employer_discoverable=True,
            )
        )
        await sync_candidate_privacy_consent(db, user.user_id, True)
        await db.commit()

        priv = (
            await db.execute(
                select(CandidatePrivacy).where(CandidatePrivacy.user_id == user.user_id)
            )
        ).scalar_one()
        assert priv.discoverable_by_employers is True
        assert priv.visibility_consent_given is True
        assert priv.allow_resume_view is True
        assert priv.allow_contact_unlock is True

        candidates = await fetch_eligible_candidates(db, limit=50)
        assert len(candidates) == 1
        assert candidates[0].consent.discoverableInLwd is True
        assert candidates[0].consent.allowResumeView is True
        assert candidates[0].consent.allowContactUnlock is True

        # Opting out via profile update sets allow_contact_unlock=False and excludes from eligible list
        await ProfileService.update_profile(
            db, user, ProfileUpdateRequest(employer_discoverable=False)
        )
        assert await fetch_eligible_candidates(db, limit=50) == []

        # Re-enabling restores allowContactUnlock=True
        await ProfileService.update_profile(
            db, user, ProfileUpdateRequest(employer_discoverable=True)
        )
        candidates = await fetch_eligible_candidates(db, limit=50)
        assert len(candidates) == 1
        assert candidates[0].consent.allowContactUnlock is True

        # Legacy profile without CandidatePrivacy row still exposes allowContactUnlock=True
        legacy_user = User(
            student_reg_id="J360-002",
            email="legacy.lwd@example.com",
            password_hash="hashed",
            role="CANDIDATE",
            status="ACTIVE",
        )
        db.add(legacy_user)
        await db.flush()
        db.add(
            Profile(
                user_id=legacy_user.user_id,
                full_name="Legacy Candidate",
                employer_discoverable=True,
            )
        )
        await db.commit()

        candidates = await fetch_eligible_candidates(db, limit=50)
        legacy_match = next(
            c for c in candidates if c.job360CandidateId == str(legacy_user.user_id)
        )
        assert legacy_match.consent.allowContactUnlock is True

    await engine.dispose()
