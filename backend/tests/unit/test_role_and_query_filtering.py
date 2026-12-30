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


@pytest.mark.asyncio
async def test_freshness_filter_windows():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        user = User(
            email="fresh@example.com",
            password_hash="hashed",
            role="CANDIDATE",
            status="ACTIVE",
        )
        db.add(user)
        await db.flush()
        db.add(
            Profile(
                user_id=user.user_id,
                full_name="Fresh Candidate",
                target_role="Software Engineer",
            )
        )

        now = datetime.utcnow()
        samples = [
            ("Fresh 6h Engineer", now - timedelta(hours=6), "fresh_6h_00000000000000000000001"),
            ("Fresh 36h Engineer", now - timedelta(hours=36), "fresh_36h_0000000000000000000001"),
            ("Fresh 5d Engineer", now - timedelta(days=5), "fresh_5d_00000000000000000000001"),
            ("Old 20d Engineer", now - timedelta(days=20), "fresh_20d_0000000000000000000001"),
        ]
        for title, posted_at, d_hash in samples:
            db.add(
                Job(
                    title=title,
                    company_name="IndiaTech",
                    description="Python FastAPI React",
                    location="Bengaluru, India",
                    source_url=f"https://example.in/{d_hash}",
                    source_platform="Naukri",
                    deduplication_hash=d_hash,
                    status="ACTIVE",
                    posted_at=posted_at,
                    synced_at=now,
                )
            )
        await db.commit()

        res_24h = await JobService.search_jobs_paginated(
            db, user=user, query="Engineer", freshness="24h", match_roles=False, auto_sync_if_low=False
        )
        titles_24h = {j["title"] for j in res_24h["jobs"]}
        assert "Fresh 6h Engineer" in titles_24h
        assert "Fresh 36h Engineer" not in titles_24h
        assert "Fresh 5d Engineer" not in titles_24h
        assert "Old 20d Engineer" not in titles_24h

        res_2d = await JobService.search_jobs_paginated(
            db, user=user, query="Engineer", freshness="2d", match_roles=False, auto_sync_if_low=False
        )
        titles_2d = {j["title"] for j in res_2d["jobs"]}
        assert {"Fresh 6h Engineer", "Fresh 36h Engineer"}.issubset(titles_2d)
        assert "Fresh 5d Engineer" not in titles_2d
        assert "Old 20d Engineer" not in titles_2d

        res_7d = await JobService.search_jobs_paginated(
            db, user=user, query="Engineer", freshness="7d", match_roles=False, auto_sync_if_low=False
        )
        titles_7d = {j["title"] for j in res_7d["jobs"]}
        assert {"Fresh 6h Engineer", "Fresh 36h Engineer", "Fresh 5d Engineer"}.issubset(titles_7d)
        assert "Old 20d Engineer" not in titles_7d

    await engine.dispose()


@pytest.mark.asyncio
async def test_it_and_non_it_job_track_filtering():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        user = User(
            email="tracks@example.com",
            password_hash="hashed",
            role="CANDIDATE",
            status="ACTIVE",
        )
        db.add(user)
        await db.flush()
        db.add(
            Profile(
                user_id=user.user_id,
                full_name="Track Seeker",
                target_role="Software Engineer",
            )
        )

        now = datetime.utcnow()
        samples = [
            ("Senior Python Backend Developer", "Build FastAPI microservices", "track_it_1_00000000000000000001"),
            ("DevOps & Cloud Engineer", "Kubernetes and AWS pipelines", "track_it_2_00000000000000000002"),
            ("Financial Analyst - FP&A", "Monthly variance & budgeting", "track_nonit_1_00000000000000001"),
            ("Technical Recruiter", "Source engineering candidates", "track_nonit_2_00000000000000002"),
            ("Civil Engineer - Site Operations", "Bridge construction supervision", "track_nonit_3_00000000000000003"),
        ]
        for title, desc, d_hash in samples:
            db.add(
                Job(
                    title=title,
                    company_name="IndiaCorp",
                    description=desc,
                    location="Bengaluru, India",
                    source_url=f"https://example.in/{d_hash}",
                    source_platform="Naukri",
                    deduplication_hash=d_hash,
                    status="ACTIVE",
                    posted_at=now - timedelta(hours=3),
                    synced_at=now,
                )
            )
        await db.commit()

        res_it = await JobService.search_jobs_paginated(
            db, user=user, job_track="it", match_roles=False, auto_sync_if_low=False
        )
        titles_it = {j["title"] for j in res_it["jobs"]}
        assert "Senior Python Backend Developer" in titles_it
        assert "DevOps & Cloud Engineer" in titles_it
        assert "Financial Analyst - FP&A" not in titles_it
        assert "Technical Recruiter" not in titles_it
        assert "Civil Engineer - Site Operations" not in titles_it

        res_non_it = await JobService.search_jobs_paginated(
            db, user=user, job_track="non_it", match_roles=False, auto_sync_if_low=False
        )
        titles_non_it = {j["title"] for j in res_non_it["jobs"]}
        assert {
            "Financial Analyst - FP&A",
            "Technical Recruiter",
            "Civil Engineer - Site Operations",
        }.issubset(titles_non_it)
        assert "Senior Python Backend Developer" not in titles_non_it
        assert "DevOps & Cloud Engineer" not in titles_non_it

    await engine.dispose()
