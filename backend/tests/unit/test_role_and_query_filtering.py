"""Regression tests for SQL-level query, source, and role-wise job filtering beyond 300 rows."""
from datetime import datetime, timedelta
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.jobs.models import Job
from app.modules.jobs.service import JobService
from app.modules.profiles.models import Profile


@pytest.mark.asyncio
async def test_role_query_and_source_filter_beyond_300_newer_jobs():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        user = User(
            email="seeker@example.com",
            password_hash="hashed",
            role="CANDIDATE",
            status="ACTIVE",
        )
        db.add(user)
        await db.flush()
        profile = Profile(
            user_id=user.user_id,
            full_name="Job Seeker",
            target_role="Telecaller",
        )
        db.add(profile)

        now = datetime.utcnow()
        # Insert 320 newer unrelated jobs from another source (> _MAX_CANDIDATE_SCAN=300)
        for idx in range(320):
            db.add(
                Job(
                    title=f"Warehouse Supervisor {idx}",
                    company_name="LogiCorp",
                    description="Logistics operations",
                    location="Mumbai, India",
                    source_url=f"https://example.in/logi/{idx}",
                    source_platform="Naukri",
                    deduplication_hash=f"logi_{idx:027d}",
                    status="ACTIVE",
                    posted_at=now - timedelta(minutes=idx),
                    synced_at=now,
                )
            )

        # Insert older Telecaller & Software Engineer jobs on Indeed India
        db.add(
            Job(
                title="Telecaller Executive",
                company_name="VoiceConnect India",
                description="Outbound customer calls in Bengaluru",
                location="Bengaluru, India",
                source_url="https://in.indeed.com/viewjob?jk=telecaller1",
                source_platform="Indeed India",
                deduplication_hash="telecaller_hash_0000000000000001",
                status="ACTIVE",
                posted_at=now - timedelta(days=5),
                synced_at=now,
            )
        )
        db.add(
            Job(
                title="Backend Software Engineer",
                company_name="TechIndia",
                description="Python & FastAPI",
                location="Hyderabad, India",
                source_url="https://in.indeed.com/viewjob?jk=swe1",
                source_platform="Indeed India",
                deduplication_hash="swe_hash_00000000000000000000001",
                status="ACTIVE",
                posted_at=now - timedelta(days=6),
                synced_at=now,
            )
        )
        await db.commit()

        # 1. Explicit query="Telecaller" finds the Telecaller job beyond the 300 newest rows
        res_query = await JobService.search_jobs_paginated(
            db, user=user, query="Telecaller", match_roles=False, auto_sync_if_low=False
        )
        assert res_query["total"] == 1
        assert res_query["jobs"][0]["title"] == "Telecaller Executive"

        # 2. Role-wise filter (match_roles=True, no query) finds registered role "Telecaller"
        res_role = await JobService.search_jobs_paginated(
            db, user=user, match_roles=True, auto_sync_if_low=False
        )
        assert res_role["total"] == 1
        assert res_role["jobs"][0]["title"] == "Telecaller Executive"

        # 3. Switching registered role to "Software Engineer" finds Software Engineer role-wise
        profile.target_role = "Software Engineer"
        await db.commit()
        res_swe = await JobService.search_jobs_paginated(
            db, user=user, match_roles=True, auto_sync_if_low=False
        )
        assert any(j["title"] == "Backend Software Engineer" for j in res_swe["jobs"])

        # 4. Source filter "Indeed India" finds both Indeed India jobs despite 320 newer Naukri jobs
        res_src = await JobService.search_jobs_paginated(
            db,
            user=user,
            source_filter="Indeed India",
            match_roles=False,
            auto_sync_if_low=False,
        )
        titles_src = {j["title"] for j in res_src["jobs"]}
        assert "Telecaller Executive" in titles_src
        assert "Backend Software Engineer" in titles_src

    await engine.dispose()
