"""Unit tests for WorkIndia and JobHai job fetchers, deduplication, expiry, and live sync."""
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.jobs.aggregators import (
    _parse_jobhai_salary_range,
    build_jobhai_reefapi_queries,
    check_workindia_job_live,
    clean_company_name,
    ensure_english_ui_job_fields,
    fetch_apify_jobhai_jobs,
    fetch_reefapi_jobhai_jobs,
    fetch_searchapi_jobhai_jobs,
    fetch_serpapi_jobhai_jobs,
    fetch_workindia_india,
    has_non_english_script,
    is_job_expired_or_stale,
    make_canonical_job_key,
    normalize_source_url,
    parse_workindia_html,
    translate_job_items_to_english,
)
from app.modules.jobs.models import Job
from app.modules.jobs.service import JobService
from app.modules.tracker.models import Application


SAMPLE_WORKINDIA_HTML = """<!DOCTYPE html>
<html>
<head>
<script type="application/ld+json">
{"@context":"https://schema.org/","@type":"ItemList","itemListElement":[
  {"@type":"ListItem","position":1,"name":"Python Backend Developer","url":"https://www.workindia.in/jobs/python_backend_developer-indiranagar-bengaluru-12345678/"},
  {"@type":"ListItem","position":2,"name":"Python Backend Developer","url":"https://www.workindia.in/jobs/python_backend_developer-koramangala-bengaluru-12345679/"},
  {"@type":"ListItem","position":3,"name":"Work From Home - Data Analyst","url":"https://www.workindia.in/jobs/work_from_home__data_analyst-andheri-mumbai-87654321/"}
]}
</script>
</head>
<body>
<script>
window.__ROUTE_DATA__={"count":5,"data":[
  {
    "id": 12345678,
    "profile_job_title": "Python Backend Developer",
    "branch_company_name": "Acme Tech Pvt Ltd (Acme Tech Pvt Ltd)",
    "branch_location_name": "Indiranagar",
    "branch_location_city_name": "bengaluru",
    "min_salary": 30000,
    "max_salary": 50000,
    "created_at": "2026-12-23T10:00:00Z",
    "expiry": "2027-11-28",
    "profile_html_description": "<p>Build FastAPI &amp; PostgreSQL services; scripts;</p>",
    "profile_qualification_required": "Graduate",
    "profile_requirement_checklist": "1+ Year Experience",
    "job_timings": "9:30 AM - 6:30 PM",
    "skills": ["python", "fastapi", "sql"],
    "profile_industry_display_name": "Programmer",
    "is_expired": false
  },
  {
    "id": 12345679,
    "profile_job_title": "Python Backend Developer",
    "branch_company_name": "Acme Tech Pvt Ltd",
    "branch_location_name": "Koramangala",
    "branch_location_city_name": "bengaluru",
    "min_salary": 30000,
    "max_salary": 50000,
    "created_at": "2026-12-23T10:00:00Z",
    "expiry": "2027-11-28",
    "profile_job_description": "Same Bengaluru role in another neighborhood",
    "is_expired": false
  },
  {
    "id": 87654321,
    "profile_job_title": "Work From Home - Data Analyst",
    "branch_company_name": "Insights India",
    "branch_location_name": "Andheri",
    "branch_location_city_name": "mumbai",
    "min_salary": 25000,
    "max_salary": 40000,
    "created_at": "2026-12-24T05:30:00Z",
    "expiry": "2027-11-28",
    "profile_job_description": "Analyze dashboards using SQL and Excel.",
    "skills": ["sql", "excel"],
    "profile_industry_display_name": "Back Office",
    "is_expired": false
  },
  {
    "id": 99999999,
    "profile_job_title": "Expired Flagged Role",
    "branch_company_name": "Old Co",
    "branch_location_city_name": "delhi",
    "created_at": "2026-12-20T10:00:00Z",
    "is_expired": true
  },
  {
    "id": 99999998,
    "profile_job_title": "Past Expiry Date Role",
    "branch_company_name": "Past Co",
    "branch_location_city_name": "delhi",
    "created_at": "2026-12-20T10:00:00Z",
    "expiry": "2023-01-22",
    "is_expired": false
  },
  {
    "id": 99999997,
    "profile_job_title": "Very Old Posting",
    "branch_company_name": "Legacy Co",
    "branch_location_city_name": "pune",
    "created_at": "2022-02-16T14:09:15Z",
    "expiry": "2027-11-28",
    "is_expired": false
  }
]};
</script>
</body>
</html>"""


def test_dedup_and_expiry_helpers():
    assert clean_company_name("Acme Tech Pvt Ltd (Acme Tech Pvt Ltd)") == "Acme Tech Pvt Ltd"
    assert (
        clean_company_name("CHETANA RAJIV ASEKAR (SUBHADRA JOBS CONSULTANCY)")
        == "CHETANA RAJIV ASEKAR (SUBHADRA JOBS CONSULTANCY)"
    )

    k1 = make_canonical_job_key("Swiggy", "Swiggy Food Delivery Job", "Alwarpet, Chennai, India")
    k2 = make_canonical_job_key("Swiggy (Swiggy)", "Swiggy Food Delivery Job", "Velachery, Chennai, India")
    k3 = make_canonical_job_key("Swiggy", "Swiggy Food Delivery Job", "Indiranagar, Bengaluru, India")
    assert k1 == k2
    assert k1 != k3

    assert normalize_source_url("https://www.workindia.in/jobs/foo-12287439/") == "workindia:12287439"
    assert is_job_expired_or_stale(datetime.utcnow() - timedelta(days=100)) is True
    assert is_job_expired_or_stale(datetime.utcnow() - timedelta(days=2), expiry="2023-01-22") is True
    assert is_job_expired_or_stale(datetime.utcnow() - timedelta(days=2), expiry="2027-11-28") is False


def test_parse_workindia_html_filters_duplicates_and_expired_jobs():
    items = parse_workindia_html(SAMPLE_WORKINDIA_HTML, default_city="bengaluru")
    # Expect only 2 unique active non-expired postings (neighborhood dup, is_expired, past expiry, and 2022 stale skipped)
    assert len(items) == 2

    first = items[0]
    assert first["source_name"] == "WorkIndia"
    assert first["source_type"] == "FEED"
    assert first["company"] == "Acme Tech Pvt Ltd"
    assert first["title"] == "Python Backend Developer"
    assert first["location"] == "Indiranagar, Bengaluru, India"
    assert first["is_remote"] is False
    assert first["salary_min"] == 360000.0
    assert first["salary_max"] == 600000.0
    assert first["source_url"] == "https://www.workindia.in/jobs/python_backend_developer-indiranagar-bengaluru-12345678/"
    assert "Build FastAPI & PostgreSQL services; scripts;" in first["description"]
    assert "Skills: python, fastapi, sql" in first["description"]
    assert first["posted_at"] == datetime(2026, 12, 23, 10, 0, 0)

    second = items[1]
    assert second["is_remote"] is True
    assert second["location"] == "Andheri, Mumbai, India"
    assert second["salary_min"] == 300000.0


@pytest.mark.asyncio
async def test_fetch_workindia_india_deduplicates_across_urls():
    def handler(request: httpx.Request) -> httpx.Response:
        if "workindia.in" in str(request.url):
            return httpx.Response(200, text=SAMPLE_WORKINDIA_HTML)
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        jobs = await fetch_workindia_india(
            client,
            query="software engineer",
            cities=("bengaluru", "mumbai"),
            max_urls=4,
        )

    assert len(jobs) == 2
    assert {j["source_name"] for j in jobs} == {"WorkIndia"}


def test_parse_jobhai_salary_range():
    assert _parse_jobhai_salary_range("₹ 15,000 - 20,000 Per Month") == (180000.0, 240000.0)
    assert _parse_jobhai_salary_range("₹ 300,000 - 500,000 Per Annum") == (300000.0, 500000.0)
    assert _parse_jobhai_salary_range(None) == (None, None)


@pytest.mark.asyncio
async def test_fetch_apify_jobhai_and_searchapi_jobhai():
    captured_apify_body = {}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.apify.com" in url:
            import json as _json

            captured_apify_body.update(_json.loads(request.content.decode("utf-8")))
            return httpx.Response(
                200,
                json=[
                    {
                        "job_id": 8891179,
                        "title": "Back Office Executive",
                        "company": "Growth Enterprises (Growth Enterprises)",
                        "location": "Bengaluru, Karnataka",
                        "salary": "₹ 18,000 - 24,000 Per Month",
                        "experience": "0 to 2 Years",
                        "qualification": "Graduate",
                        "job_type": "Full Time",
                        "posted_on": "Posted a day ago",
                        "expiry": "2027-11-28",
                        "url": "https://www.jobhai.com/back-office-data-entry-back-office-executive-job-in-growth-8891179-jid",
                    },
                    {
                        "job_id": 8891179,
                        "title": "Back Office Executive",
                        "company": "Growth Enterprises",
                        "location": "Indiranagar, Bangalore, India",
                        "posted_on": "Posted a day ago",
                        "url": "https://www.jobhai.com/hi/back-office-data-entry-back-office-executive-job-in-growth-8891179-jid",
                    },
                    {
                        "job_id": 8891180,
                        "title": "SEO Helper",
                        "company": "None",
                        "location": "Vijaya Bank Layout",
                        "input_source_key": "start_url:https://api.jobhai.com/seo-js/open/v2/jobs?page_url=jobs-in-bangalore-page-1-cty",
                        "posted_on": "Posted 3 hours ago",
                        "url": "https://www.jobhai.com/back-office-seo-helper-job-in-company-8891180-jid",
                    },
                    {
                        "jobId": "jh-101-exp",
                        "title": "Expired Back Office",
                        "company": "Old Co",
                        "location": "Bengaluru, Karnataka",
                        "posted": "2026-12-23T08:00:00Z",
                        "isExpired": True,
                        "jobUrl": "https://www.jobhai.com/job/back-office-exp",
                    },
                    {
                        "jobId": "jh-102",
                        "title": "US Operations Lead",
                        "company": "Foreign Co",
                        "location": "Austin, USA",
                        "jobUrl": "https://www.jobhai.com/job/foreign",
                    },
                ],
            )
        if "searchapi.io" in url:
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "title": "Field Sales Executive",
                            "company_name": "PayLocal India",
                            "location": "Delhi, India",
                            "via": "via JobHai",
                            "description": "Merchant onboarding in Delhi NCR",
                            "detected_extensions": {
                                "posted_at": "1 day ago",
                                "salary": "₹ 20,000 - 28,000 Per Month",
                                "work_from_home": False,
                            },
                            "apply_links": [
                                {"title": "JobHai", "link": "https://www.jobhai.com/job/field-sales-202"}
                            ],
                        },
                        {
                            "title": "Other Portal Role",
                            "company_name": "Other Co",
                            "location": "Delhi, India",
                            "via": "via SomeOtherBoard",
                            "apply_links": [
                                {"title": "SomeOtherBoard", "link": "https://other.example.com/1"}
                            ],
                        },
                    ]
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        apify_jobs = await fetch_apify_jobhai_jobs(
            client, query="back office", api_token="test-token"
        )
        searchapi_jobs = await fetch_searchapi_jobhai_jobs(
            client, query="field sales", api_key="test-key", max_requests=1
        )

    assert "Urls" in captured_apify_body and "item_limit" in captured_apify_body
    assert normalize_source_url(apify_jobs[0]["source_url"]) == "jobhai:8891179"
    assert len(apify_jobs) == 2
    assert apify_jobs[0]["source_name"] == "JobHai"
    assert apify_jobs[0]["salary_min"] == 216000.0
    assert apify_jobs[0]["salary_max"] == 288000.0
    assert apify_jobs[0]["location"] == "Bengaluru, Karnataka, India"
    assert "Job Type: Full Time" in apify_jobs[0]["description"]
    assert apify_jobs[1]["company"] == "Company"
    assert apify_jobs[1]["location"] == "Vijaya Bank Layout, Bengaluru, India"

    assert len(searchapi_jobs) == 1
    assert searchapi_jobs[0]["source_name"] == "JobHai"
    assert searchapi_jobs[0]["source_url"] == "https://www.jobhai.com/job/field-sales-202"
    assert searchapi_jobs[0]["salary_min"] == 240000.0


@pytest.mark.asyncio
async def test_job_service_sync_and_search_exclude_duplicates_and_expired():
    from app.modules.jobs.service import _RECENT_SYNC_CACHE

    _RECENT_SYNC_CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    fake_items = parse_workindia_html(SAMPLE_WORKINDIA_HTML, default_city="bengaluru") + [
        {
            "company": "Acme Tech Pvt Ltd",
            "domain": "workindia.in",
            "source_name": "WorkIndia",
            "source_type": "FEED",
            "title": "Python Backend Developer",
            "location": "Whitefield, Bangalore, Karnataka, India",
            "is_remote": False,
            "salary_min": 360000.0,
            "salary_max": 600000.0,
            "source_url": "https://www.workindia.in/jobs/python_backend_developer-whitefield-bengaluru-12345680/",
            "description": "Cross-neighborhood duplicate",
            "posted_at": datetime.utcnow(),
        },
        {
            "company": "Expired Corp",
            "domain": "workindia.in",
            "source_name": "WorkIndia",
            "source_type": "FEED",
            "title": "Stale Backend Developer",
            "location": "Pune, India",
            "is_remote": False,
            "source_url": "https://www.workindia.in/jobs/stale-1/",
            "description": "Old listing",
            "posted_at": datetime.utcnow() - timedelta(days=120),
        },
        {
            "company": "JobHai Partner",
            "domain": "jobhai.com",
            "source_name": "JobHai",
            "source_type": "API",
            "title": "Telecaller Executive",
            "location": "Gurugram, India",
            "is_remote": False,
            "salary_min": 216000.0,
            "salary_max": 264000.0,
            "source_url": "https://www.jobhai.com/job/telecaller-1",
            "description": "Inbound & outbound customer calls",
            "posted_at": datetime(2026, 12, 24, 6, 0, 0),
        },
    ]

    async with session_maker() as db:
        user = User(email="preview@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        with patch(
            "app.modules.jobs.service.collect_all_india_jobs",
            new=AsyncMock(return_value=fake_items),
        ):
            inserted = await JobService.sync_external_sources(db, query="Software Engineer")
            # Only 3 unique non-expired items should insert (Whitefield dup + 120d stale rejected)
            assert inserted == 3
            inserted_dup = await JobService.sync_external_sources(db, query="Software Engineer")
            assert inserted_dup == 0

            # Also verify expire_stale_jobs closes stale rows even if synced_at is recent
            db.add(
                Job(
                    title="Old Synced Today Role",
                    company_name="LegacyCorp",
                    description="Old role",
                    location="Pune, India",
                    source_url="https://example.in/old-today",
                    source_platform="WorkIndia",
                    deduplication_hash="oldtoday123456789012345678901234",
                    status="ACTIVE",
                    posted_at=datetime.utcnow() - timedelta(days=110),
                    synced_at=datetime.utcnow(),
                )
            )
            await db.commit()
            closed = await JobService.expire_stale_jobs(db, days=90)
            assert closed == 1

            # Verify live on-demand search works when source_filter='WorkIndia' without NameError
            wi_res = await JobService.search_jobs_paginated(
                db, user=user, query="Python Backend Developer", source_filter="WorkIndia", auto_sync_if_low=True
            )
            assert wi_res["total"] == 1
            assert wi_res["jobs"][0]["company_name"] == "Acme Tech Pvt Ltd"

        rows = (await db.execute(select(Job).where(Job.status == "ACTIVE"))).scalars().all()
        assert {"WorkIndia", "JobHai"}.issubset({r.source_platform for r in rows})
        removed_row = (
            await db.execute(select(Job).where(Job.title == "Old Synced Today Role"))
        ).scalar_one_or_none()
        assert removed_row is None

    await engine.dispose()


@pytest.mark.asyncio
async def test_check_workindia_job_live_states():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "active-123/" in url:
            return httpx.Response(
                200,
                text='<script>window.__ROUTE_DATA__={"id":123,"created_at":"2026-12-23T10:00:00Z","expiry":"2027-11-28","is_expired":false};</script>',
            )
        if "expired-456/" in url:
            return httpx.Response(
                200,
                text='<script>window.__ROUTE_DATA__={"id":456,"created_at":"2026-12-23T10:00:00Z","expiry":"2023-01-22","is_expired":false};</script>',
            )
        if "deleted-789/" in url:
            return httpx.Response(302, headers={"Location": "https://www.workindia.in/"})
        if str(request.url) == "https://www.workindia.in/":
            return httpx.Response(200, text="<html>Home</html>")
        if "blocked-999/" in url:
            return httpx.Response(403, text="CloudFront block")
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await check_workindia_job_live(client, "https://www.workindia.in/jobs/active-123/") == "ACTIVE"
        assert await check_workindia_job_live(client, "https://www.workindia.in/jobs/expired-456/") == "REMOVED"
        assert await check_workindia_job_live(client, "https://www.workindia.in/jobs/deleted-789/") == "REMOVED"
        assert await check_workindia_job_live(client, "https://www.workindia.in/jobs/missing-111/") == "REMOVED"
        assert await check_workindia_job_live(client, "https://www.workindia.in/jobs/blocked-999/") == "UNKNOWN"


@pytest.mark.asyncio
async def test_reconcile_live_jobs_deletes_unreferenced_and_closes_tracked():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    stale_sync = datetime.utcnow() - timedelta(hours=12)

    async with session_maker() as db:
        user = User(email="reconcile@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        j_active = Job(
            title="Live Role",
            company_name="LiveCo",
            description="Active",
            location="Bengaluru, India",
            source_url="https://www.workindia.in/jobs/live-100/",
            source_platform="WorkIndia",
            deduplication_hash="live1000000000000000000000000000",
            status="ACTIVE",
            posted_at=datetime.utcnow(),
            synced_at=stale_sync,
        )
        j_removed = Job(
            title="Removed Role",
            company_name="DeadCo",
            description="Deleted on portal",
            location="Pune, India",
            source_url="https://www.workindia.in/jobs/removed-200/",
            source_platform="WorkIndia",
            deduplication_hash="removed2000000000000000000000000",
            status="ACTIVE",
            posted_at=datetime.utcnow(),
            synced_at=stale_sync,
        )
        j_tracked_removed = Job(
            title="Tracked Removed Role",
            company_name="TrackedCo",
            description="User applied",
            location="Mumbai, India",
            source_url="https://www.workindia.in/jobs/removed-300/",
            source_platform="WorkIndia",
            deduplication_hash="tracked3000000000000000000000000",
            status="ACTIVE",
            posted_at=datetime.utcnow(),
            synced_at=stale_sync,
        )
        db.add_all([j_active, j_removed, j_tracked_removed])
        await db.flush()
        db.add(
            Application(
                user_id=user.user_id,
                job_id=j_tracked_removed.job_id,
                status="APPLIED",
            )
        )
        await db.commit()

        async def fake_check(_client, _source, url: str) -> str:
            if "live-100" in url:
                return "ACTIVE"
            if "removed-" in url:
                return "REMOVED"
            return "UNKNOWN"

        with patch("app.modules.jobs.service.check_portal_job_live", side_effect=fake_check):
            stats = await JobService.reconcile_live_jobs(db, verify_limit=10, stale_verify_hours=6)

        assert stats["checked"] == 3
        assert stats["removed"] == 2
        assert stats["still_active"] == 1

        assert (await db.execute(select(Job).where(Job.job_id == j_removed.job_id))).scalar_one_or_none() is None
        tracked = (await db.execute(select(Job).where(Job.job_id == j_tracked_removed.job_id))).scalar_one()
        assert tracked.status == "CLOSED"
        active = (await db.execute(select(Job).where(Job.job_id == j_active.job_id))).scalar_one()
        assert active.status == "ACTIVE"
        assert active.synced_at > stale_sync

    await engine.dispose()


def test_parse_workindia_single_jd_route_data():
    single_jd_html = """<!DOCTYPE html><html><body><script>
    window.__ROUTE_DATA__={
      "id": 11678173,
      "profile_job_title": "Bpo Telecaller",
      "branch_company_name": "Shree Shyam Ji Tredars",
      "branch_location_name": "Shamshabad Road",
      "branch_location_city_name": "agra",
      "min_salary": 15000,
      "max_salary": 20000,
      "created_at": "2026-12-23T10:39:16Z",
      "expiry": "2027-02-01",
      "profile_job_description": "Outbound calling role",
      "is_expired": false
    };
    </script></body></html>"""
    items = parse_workindia_html(
        single_jd_html,
        default_city="agra",
        page_url="https://www.workindia.in/jobs/bpo_telecaller-shamshabad_road-agra-11678173/",
    )
    assert len(items) == 1
    assert items[0]["title"] == "Bpo Telecaller"
    assert items[0]["location"] == "Shamshabad Road, Agra, India"
    assert items[0]["salary_min"] == 180000.0
    assert items[0]["source_url"].endswith("-11678173/")


@pytest.mark.asyncio
async def test_search_sql_filter_finds_matching_job_beyond_300_scan_limit():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="scale_sql@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        now = datetime.utcnow()
        # Insert 310 newer unrelated jobs plus 1 slightly older target WorkIndia job
        bulk_jobs = [
            Job(
                title=f"Delivery Executive {i}",
                company_name=f"Logistics {i}",
                description="Parcel delivery",
                location="Bengaluru, India",
                source_url=f"https://www.workindia.in/jobs/delivery-{i}/",
                source_platform="WorkIndia",
                deduplication_hash=f"hash_{i:027d}",
                status="ACTIVE",
                posted_at=now - timedelta(minutes=i),
                synced_at=now,
            )
            for i in range(310)
        ]
        bulk_jobs.append(
            Job(
                title="Rare Quantum Compiler Engineer",
                company_name="DeepTech Labs",
                description="LLVM and Rust compiler work",
                location="Bengaluru, India",
                source_url="https://www.workindia.in/jobs/quantum-999999/",
                source_platform="WorkIndia",
                deduplication_hash="quantum999999999999999999999999",
                status="ACTIVE",
                posted_at=now - timedelta(days=5),
                synced_at=now,
            )
        )
        db.add_all(bulk_jobs)
        await db.commit()

        res = await JobService.search_jobs_paginated(
            db,
            user=user,
            query="Quantum Compiler",
            source_filter="WorkIndia",
            auto_sync_if_low=False,
        )
        assert res["total"] == 1
        assert res["jobs"][0]["title"] == "Rare Quantum Compiler Engineer"

    await engine.dispose()


@pytest.mark.asyncio
async def test_fetch_reefapi_jobhai_filters_expired_dups_and_non_jobhai():
    assert has_non_english_script("Packing Staff — ₹15K–₹18K • Full-time") is False
    assert has_non_english_script("हेल्पर पैकिंग स्टाफ") is True
    assert has_non_english_script("ఇండియన్ మరియు తండూర్ కుక్") is True
    ui_t, ui_c, ui_l, ui_d = ensure_english_ui_job_fields(
        "కంపెనీ డ్రైవర్",
        "Luix",
        "Jaipur, Rajasthan",
        "Driving role • శ్రమ/సహాయకుడు Full Time",
        "https://www.jobhai.com/te/driver-company-driver-job-in-luix-22-godown-jaipur-12345",
    )
    assert not has_non_english_script(f"{ui_t} {ui_c} {ui_l} {ui_d}")
    assert "Company Driver" in ui_t
    assert _parse_jobhai_salary_range("₹15K–₹18K a month") == (180000.0, 216000.0)
    assert _parse_jobhai_salary_range("₹8L–₹12L a year") == (800000.0, 1200000.0)
    assert make_canonical_job_key("Hotel", "కుక్", "Mumbai") != make_canonical_job_key(
        "Hotel", "డెలివరీ బాయ్", "Mumbai"
    )
    assert normalize_source_url(
        "https://www.jobhai.com/sales-job-123/?utm_campaign=google_jobs_apply&utm_source=google"
    ) == "https://www.jobhai.com/sales-job-123"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-api-key") == "ak_test_key"
        return httpx.Response(
            200,
            json={
                "ok": True,
                "data": {
                    "jobs": [
                        {
                            "title": "Sales Admission Counsellor",
                            "company": "Jobsdial",
                            "location": "Kachohalli",
                            "via": "Job Hai",
                            "posted_at": "5 days ago",
                            "salary": "₹15K–₹18K a month",
                            "schedule_type": "Full–time",
                            "qualification": "Graduate",
                            "description": "Admission counselling in Bengaluru.",
                            "apply_options": [
                                {
                                    "title": "Job Hai",
                                    "link": "https://www.jobhai.com/sales-admission-101?utm_campaign=google_jobs_apply",
                                }
                            ],
                        },
                        {
                            # Same canonical job & URL (only utm_source differs) -> deduplicated
                            "title": "Sales Admission Counsellor",
                            "company": "Jobsdial",
                            "location": "Bengaluru, Karnataka",
                            "via": "Job Hai",
                            "posted_at": "5 days ago",
                            "description": "Duplicate item",
                            "apply_options": [
                                {
                                    "title": "Job Hai",
                                    "link": "https://www.jobhai.com/sales-admission-101?utm_source=other",
                                }
                            ],
                        },
                        {
                            # Posted on Shine hiring internally for JobHai (not a JobHai listing)
                            "title": "Branch Manager (JobHai)",
                            "company": "Info Edge India Ltd",
                            "location": "Bengaluru, Karnataka",
                            "via": "Shine",
                            "posted_at": "9 days ago",
                            "description": "Join Info Edge",
                            "apply_options": [{"title": "Shine", "link": "https://www.shine.com/jobs/123"}],
                        },
                        {
                            # Older than 90 days -> rejected
                            "title": "Old Telecaller",
                            "company": "Legacy Co",
                            "location": "Delhi",
                            "via": "Job Hai",
                            "posted_at": "4 months ago",
                            "description": "Old listing",
                            "apply_options": [{"title": "Job Hai", "link": "https://www.jobhai.com/old-202"}],
                        },
                        {
                            # Regional language job is kept AND translated to English for UI
                            "title": "हेल्पर पैकिंग स्टाफ",
                            "company": "Officenow India",
                            "location": "Sonipat, Haryana",
                            "via": "Job Hai",
                            "posted_at": "2 days ago",
                            "description": "हमारी टीम में हेल्पर चाहिए।",
                            "apply_options": [
                                {"title": "Job Hai", "link": "https://www.jobhai.com/hi/helper-packing-404"}
                            ],
                        },
                        {
                            # Expired text cue -> rejected
                            "title": "Closed Helper",
                            "company": "Closed Co",
                            "location": "Mumbai",
                            "via": "Job Hai",
                            "posted_at": "3 days ago",
                            "description": "This job is no longer accepting applications.",
                            "apply_options": [{"title": "Job Hai", "link": "https://www.jobhai.com/closed-303"}],
                        },
                    ]
                },
            },
        )

    async def fake_groq(**_kwargs):
        return '[{"id": 1, "title": "Helper Packing Staff", "company": "Officenow India", "location": "Sonipat, Haryana", "description": "Helper required in our team."}]'

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        with patch("app.ai.groq_client.generate_groq_completion", side_effect=fake_groq):
            items = await fetch_reefapi_jobhai_jobs(
                client,
                query="",
                api_key="ak_test_key",
                queries=["jobhai jobs bangalore"],
                max_requests=1,
            )

    assert len(items) == 2
    assert items[0]["source_name"] == "JobHai"
    assert items[0]["company"] == "Jobsdial"
    assert items[0]["location"] == "Kachohalli, Bengaluru, India"
    assert items[0]["salary_min"] == 180000.0
    assert items[0]["salary_max"] == 216000.0
    assert "Qualification: Graduate" in items[0]["description"]
    assert items[1]["title"] == "Helper Packing Staff"
    assert not has_non_english_script(items[1]["description"])

    planned = build_jobhai_reefapi_queries()
    assert len(planned) > 400
    assert len(planned) == len({q.lower() for q in planned})

    called_queries = []

    def offset_handler(request: httpx.Request) -> httpx.Response:
        import json as _json

        called_queries.append(_json.loads(request.content.decode("utf-8"))["q"])
        return httpx.Response(200, json={"ok": True, "data": {"jobs": []}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(offset_handler)) as client:
        status_out = {}
        await fetch_reefapi_jobhai_jobs(
            client,
            api_key="ak_test_key",
            queries=planned,
            offset=40,
            max_requests=3,
            status_out=status_out,
        )
    assert called_queries == planned[40:43]
    assert status_out["requests"] == 3

    # Verify transient warming-up 429 retries cleanly instead of aborting early
    warm_attempts = {"count": 0}

    def retry_handler(_request: httpx.Request) -> httpx.Response:
        warm_attempts["count"] += 1
        if warm_attempts["count"] == 1:
            return httpx.Response(
                429,
                json={"ok": False, "error": {"code": "RATE_LIMITED", "message": "warming up", "retryable": True}},
            )
        return httpx.Response(
            200,
            json={
                "ok": True,
                "data": {
                    "jobs": [
                        {
                            "title": "Telecaller Executive",
                            "company": "Kochi Staffing",
                            "location": "Kochi, Kerala",
                            "via": "Job Hai",
                            "posted_at": "2 days ago",
                            "salary": "₹18K a month",
                            "description": "Voice process in Kochi.",
                            "apply_options": [{"title": "Job Hai", "link": "https://www.jobhai.com/telecaller-kochi-555"}],
                        }
                    ]
                },
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(retry_handler)) as client:
        with patch("app.modules.jobs.aggregators.asyncio.sleep", new=AsyncMock()):
            retried = await fetch_reefapi_jobhai_jobs(
                client,
                api_key="ak_test_key",
                queries=planned,
                offset=40,
                max_requests=5,
            )
    assert len(retried) == 1
    assert retried[0]["title"] == "Telecaller Executive"
    assert warm_attempts["count"] >= 2


@pytest.mark.asyncio
async def test_fetch_serpapi_jobhai_pagination_and_source_link():
    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        if params.get("next_page_token") == "tok-page-2":
            return httpx.Response(
                200,
                json={
                    "jobs_results": [
                        {
                            "title": "Warehouse Supervisor",
                            "company_name": "FastShip Logistics",
                            "location": "Madurai, Tamil Nadu",
                            "via": "Job Hai",
                            "source_link": "https://www.jobhai.com/warehouse-supervisor-job-900111-jid",
                            "detected_extensions": {"salary": "₹22K a month", "schedule_type": "Full-time"},
                            "description": "Manage dispatch teams.",
                        }
                    ]
                },
            )
        page1_rows = [
            {
                "title": f"Delivery Executive {i}",
                "company_name": f"Fleet {i}",
                "location": "Madurai, Tamil Nadu",
                "via": "Job Hai",
                "source_link": f"https://www.jobhai.com/delivery-exec-{i}-job-80010{i}-jid",
                "detected_extensions": {"salary": "₹18K a month", "schedule_type": "Full-time"},
                "description": "Local parcel delivery.",
            }
            for i in range(6)
        ] + [
            {
                "title": "Other Site Manager",
                "company_name": "OtherBoard",
                "location": "Madurai, Tamil Nadu",
                "via": "LinkedIn",
                "source_link": "https://www.linkedin.com/jobs/view/999",
                "description": "Should be excluded",
            }
        ]
        return httpx.Response(
            200,
            json={
                "jobs_results": page1_rows,
                "serpapi_pagination": {"next_page_token": "tok-page-2"},
            },
        )

    status_out = {}
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        items = await fetch_serpapi_jobhai_jobs(
            client,
            query="",
            api_key="serp-test-key",
            queries=["jobhai jobs madurai"],
            max_requests=5,
            paginate_pages=2,
            status_out=status_out,
        )

    assert status_out["requests"] == 2
    assert len(items) == 7
    assert normalize_source_url(items[-1]["source_url"]) == "jobhai:900111"
    assert items[-1]["salary_min"] == 264000.0
    assert "Schedule: Full-time" in items[-1]["description"]


@pytest.mark.asyncio
async def test_fetch_exa_jobhai_jobs_parses_cards_anchors_dates_and_dedups():
    from app.modules.jobs.aggregators import _parse_jobhai_exa_listing_markdown, fetch_exa_jobhai_jobs

    sample_md = """12496 Jobs in Delhi | Find Job Openings in Delhi - Dec 25, 2026

# 12496 Jobs in Delhi

### Back Office Assistant Operations Manager

₹ 25,000 - 60,000 per month

Sakhi Inc

Mayapuri Industrial Area Phase II, Delhi

Skills: MS Excel, Data Entry

Graduate

Join Sakhi Inc as a Assistant Operations Manager in the Back Office / Data Entry sector. This job role is located in Mayapuri Industrial Area Phase II, Delhi.

Posted 9 hours ago

### BPO Telecaller

₹ 18,000 - 42,000 per month *

Sr Oriented Work from home 0 - 6+ years Experience in Customer Support / TeleCaller

The vacancy is in Indira Nagar, Bangalore. Join Sr Oriented as a BPO Telecaller in the Customer Support / TeleCaller sector.

Posted a day ago

### Popular Questions

What are the latest active job opportunities available in Delhi right now?
₹15,000 - ₹25,000 per month average.

### Jobs In Nagpur Cty

What are the latest verified job opportunities listed in Nagpur right now?

Ans: Salary ranges from ₹12,000 per month.
"""

    stale_md = """14000 Jobs in Delhi | Find Job Openings in Delhi - Jan 10, 2026

### Old Expired Role

₹ 15,000 - 20,000 per month

Legacy Corp

Okhla, Delhi

Posted 2 days ago
"""

    parsed = _parse_jobhai_exa_listing_markdown(
        "https://www.jobhai.com/jobs-in-delhi-cty",
        sample_md,
        page_title="12496 Jobs in Delhi - Dec 25, 2026",
        crawled_live=True,
    )
    assert len(parsed) == 2
    assert parsed[0]["title"] == "Back Office Assistant Operations Manager"
    assert parsed[0]["company"] == "Sakhi Inc"
    assert parsed[0]["salary_min"] == 300000.0
    assert parsed[0]["salary_max"] == 720000.0
    assert "?jh=" in parsed[0]["source_url"]
    assert parsed[1]["company"] == "Sr Oriented"
    assert "Indira Nagar" in parsed[1]["location"]
    assert parsed[1]["is_remote"] is True
    assert normalize_source_url(parsed[0]["source_url"]) != normalize_source_url(parsed[1]["source_url"])

    # Older snapshot header >90 days must be skipped cleanly as stale
    assert _parse_jobhai_exa_listing_markdown(
        "https://www.jobhai.com/jobs-in-delhi-page-99-cty",
        stale_md,
        page_title="14000 Jobs in Delhi - Jan 10, 2026",
        crawled_live=False,
    ) == []

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "costDollars": {"total": 0.001},
                "statuses": [{"id": "https://www.jobhai.com/jobs-in-delhi-cty", "status": "success", "source": "crawled"}],
                "results": [
                    {
                        "url": "https://www.jobhai.com/jobs-in-delhi-cty",
                        "title": "12496 Jobs in Delhi - Dec 25, 2026",
                        "text": sample_md,
                    }
                ],
            },
        )

    status_out = {}
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        exa_items = await fetch_exa_jobhai_jobs(
            client,
            api_key="exa-test-key",
            urls=["https://www.jobhai.com/jobs-in-delhi-cty"],
            max_pages=5,
            livecrawl="preferred",
            status_out=status_out,
        )
    assert len(exa_items) == 2
    assert status_out["pages_succeeded"] == 1
    assert status_out["cost_usd"] == 0.001


@pytest.mark.asyncio
async def test_fetch_workindia_india_offset_rotation_covers_diverse_cities():
    from app.modules.jobs.aggregators import fetch_workindia_india

    requested_urls: List[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(200, text="<html></html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await fetch_workindia_india(client, query="software engineer", max_urls=6, offset=0)
        batch_zero = list(requested_urls)
        requested_urls.clear()
        await fetch_workindia_india(client, query="software engineer", max_urls=6, offset=25)
        batch_rot = list(requested_urls)

    assert len(batch_zero) == 6
    assert len(batch_rot) == 6
    assert batch_zero != batch_rot


@pytest.mark.asyncio
async def test_fetch_exa_workindia_jobs_parses_cards_links_and_dates():
    from app.modules.jobs.aggregators import _parse_workindia_exa_listing_markdown, fetch_exa_workindia_jobs

    sample_wi_md = """10000+ Jobs in Mumbai

# Jobs in Mumbai

## Delivery Partner

Rs. 35000 - Rs. 59000

Boisar, Mumbai

Delivery Fresher No English Required

MANNEKERG SOLUTIONS PRIVATE LIMITED < 10th Pass / Male Only Posted on: 12/25/2026

New

## Medical Representative

Rs. 15000 - Rs. 20000

Sangam Nagar, Indore

Field Sales 2+ Years of Experience Speak Thoda English

Tejaschem Co 12th Pass / Male Only Posted on: 12/24/2026

## Jobs in Mumbai - December 2026

Why Mumbai is hiring across sectors.
"""
    links = [
        "https://www.workindia.in/jobs/delivery_partner-boisar-mumbai-12289505/",
        "https://www.workindia.in/jobs/medical_representative-sangam_nagar-indore-12304211/",
    ]
    parsed = _parse_workindia_exa_listing_markdown(
        "https://www.workindia.in/jobs-in-mumbai/",
        sample_wi_md,
        links=links,
        default_city="mumbai",
    )
    assert len(parsed) == 2
    assert parsed[0]["title"] == "Delivery Partner"
    assert parsed[0]["company"] == "MANNEKERG SOLUTIONS PRIVATE LIMITED"
    assert parsed[0]["salary_min"] == 420000.0
    assert parsed[0]["salary_max"] == 708000.0
    assert normalize_source_url(parsed[0]["source_url"]) == "workindia:12289505"
    assert parsed[1]["company"] == "Tejaschem Co"
    assert normalize_source_url(parsed[1]["source_url"]) == "workindia:12304211"

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "costDollars": {"total": 0.001},
                "results": [
                    {
                        "url": "https://www.workindia.in/jobs-in-mumbai/",
                        "text": sample_wi_md,
                        "extras": {"links": links},
                    }
                ],
            },
        )

    status_out = {}
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        exa_wi = await fetch_exa_workindia_jobs(
            client,
            url_targets=[("https://www.workindia.in/jobs-in-mumbai/", "mumbai")],
            api_key="exa-test-key",
            max_pages=5,
            status_out=status_out,
        )
    assert len(exa_wi) == 2
    assert status_out["cost_usd"] == 0.001


@pytest.mark.asyncio
async def test_live_portal_updates_active_job_and_normalizes_corp_suffix_dedup():
    from sqlalchemy import select
    from app.modules.jobs.aggregators import make_canonical_job_key
    from app.modules.jobs.models import Company, Job, JobSource
    from app.modules.jobs.service import JobService, make_dedup_hash

    assert make_canonical_job_key("Acme Services Pvt Ltd", "Accountant", "Bhopal, India") == make_canonical_job_key(
        "ACME SERVICES PRIVATE LIMITED", "Accountant", "Vidya Nagar, Bhopal, India"
    )

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_maker() as db_session:
        comp = Company(name="Acme Staffing Pvt Ltd", domain="workindia.in")
        src = JobSource(source_name="WorkIndia", source_type="FEED", is_active=True)
        db_session.add_all([comp, src])
        await db_session.flush()

        old_posted = datetime.utcnow() - timedelta(days=5)
        existing = Job(
            company_id=comp.company_id,
            source_id=src.source_id,
            title="Delivery Executive",
            company_name="Acme Staffing Pvt Ltd",
            description="Old brief description",
            location="Indore, India",
            is_remote=False,
            salary_min=180000.0,
            salary_max=220000.0,
            source_url="https://www.workindia.in/jobs/delivery_exec-indore-991122/",
            source_platform="WorkIndia",
            deduplication_hash=make_dedup_hash("Acme Staffing Pvt Ltd", "Delivery Executive", "Indore, India"),
            status="ACTIVE",
            posted_at=old_posted,
            synced_at=old_posted,
        )
        closed_job = Job(
            company_id=comp.company_id,
            source_id=src.source_id,
            title="Closed Role",
            company_name="Acme Staffing Pvt Ltd",
            description="Already closed on portal",
            location="Indore, India",
            source_url="https://www.workindia.in/jobs/closed-991199/",
            source_platform="WorkIndia",
            deduplication_hash=make_dedup_hash("Acme Staffing Pvt Ltd", "Closed Role", "Indore, India"),
            status="CLOSED",
            posted_at=old_posted,
            synced_at=old_posted,
        )
        user = User(email="activecheck@example.in", password_hash="hashed")
        db_session.add_all([existing, closed_job, user])
        await db_session.commit()

        new_posted = datetime.utcnow() - timedelta(hours=2)
        updated_payload = [
            {
                "company": "Acme Staffing Private Limited",
                "domain": "workindia.in",
                "source_name": "WorkIndia",
                "source_type": "FEED",
                "title": "Delivery Executive",
                "location": "Vijay Nagar, Indore, India",
                "is_remote": True,
                "salary_min": 240000.0,
                "salary_max": 300000.0,
                "source_url": "https://www.workindia.in/jobs/delivery_exec-indore-991122/",
                "description": "Updated delivery executive opening with fuel allowance and incentives.",
                "posted_at": new_posted,
                "expiry": None,
            }
        ]

        with patch("app.modules.jobs.service.fetch_workindia_india", new=AsyncMock(return_value=updated_payload)):
            stats = await JobService.sync_external_sources_detailed(
                db_session,
                query="Delivery",
                verify_limit=0,
                source_filter="WorkIndia",
            )

        assert stats["inserted"] == 0
        assert stats["updated"] == 1

        refreshed = (await db_session.execute(select(Job).where(Job.job_id == existing.job_id))).scalar_one()
        assert refreshed.salary_min == 240000.0
        assert refreshed.salary_max == 300000.0
        assert refreshed.is_remote is True
        assert "fuel allowance" in refreshed.description
        assert refreshed.posted_at >= new_posted - timedelta(seconds=5)

        visible_titles = {
            item["title"]
            for item in await JobService.search_jobs(
                db_session, user, match_roles=False, india_only=True, source_filter="WorkIndia"
            )
        }
        assert "Delivery Executive" in visible_titles
        assert "Closed Role" not in visible_titles

    await engine.dispose()
