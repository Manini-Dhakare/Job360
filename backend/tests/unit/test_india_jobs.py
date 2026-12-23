"""Unit tests for India-only job aggregators, timestamp parsing, and JobService sync/search."""
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.jobs.models import Job
from app.modules.jobs.aggregators import (
    collect_all_india_jobs,
    fetch_adzuna_india,
    fetch_jsearch_india,
    fetch_jooble_india,
    fetch_manpowergroup_india,
    fetch_quikr_india,
    fetch_sulekha_india,
    is_india_job,
    parse_posted_at,
    parse_rss_jobs,
    strip_html,
)
from app.modules.jobs.service import JobService, SEED_JOBS, matches_target_roles
from app.modules.tracker.service import TrackerService


def test_is_india_job_filters_strictly():
    assert is_india_job("Bengaluru, India") is True
    assert is_india_job("Hyderabad") is True
    assert is_india_job("Gurugram, Haryana") is True
    assert is_india_job("Remote (India)") is True
    assert is_india_job("Remote", title="Backend Engineer - India") is True

    assert is_india_job("San Francisco, CA") is False
    assert is_india_job("London, United Kingdom") is False
    assert is_india_job("Remote (US Only)") is False
    assert is_india_job("US-Remote", title="Account Executive", description="Global offices including India") is False
    assert is_india_job("Remote", title="Backend Engineer", description="US timezone only") is False
    assert is_india_job("") is False


def test_parse_posted_at_formats():
    iso_utc = parse_posted_at("2026-12-01T10:30:00Z")
    assert iso_utc == datetime(2026, 12, 1, 10, 30, 0)

    iso_ist = parse_posted_at("2026-12-01T16:00:00+05:30")
    assert iso_ist == datetime(2026, 12, 1, 10, 30, 0)

    rfc_dt = parse_posted_at("Tue, 01 Dec 2026 09:15:00 GMT")
    assert rfc_dt == datetime(2026, 12, 1, 9, 15, 0)

    epoch_sec = parse_posted_at(1764585000)
    assert isinstance(epoch_sec, datetime)

    epoch_ms = parse_posted_at(1764585000000)
    assert epoch_ms == epoch_sec

    rel_hours = parse_posted_at("3 hours ago")
    assert datetime.utcnow() - rel_hours >= timedelta(hours=2, minutes=59)

    rel_days = parse_posted_at("2 days ago")
    assert datetime.utcnow() - rel_days >= timedelta(days=1, hours=23)


def test_strip_html_and_rss_parser():
    cleaned = strip_html("<p>Build <b>APIs</b> &amp; services.<br>Bengaluru</p>")
    assert "Build APIs & services." in cleaned
    assert "Bengaluru" in cleaned

    double_escaped = strip_html("&lt;div class=&quot;content-intro&quot;&gt;&lt;p&gt;Figma India&lt;/p&gt;&lt;/div&gt;")
    assert double_escaped == "Figma India"

    xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>Python Developer - Pune</title>
        <link>https://example.in/jobs/1</link>
        <description>&lt;p&gt;FastAPI &amp;amp; PostgreSQL&lt;/p&gt;</description>
        <pubDate>Tue, 01 Dec 2026 08:00:00 GMT</pubDate>
      </item>
    </channel></rss>"""
    parsed = parse_rss_jobs(xml, "IndiaRSS", "https://example.in")
    assert len(parsed) == 1
    assert parsed[0]["title"] == "Python Developer - Pune"
    assert parsed[0]["posted_at"] == datetime(2026, 12, 1, 8, 0, 0)


@pytest.mark.asyncio
async def test_provider_fetchers_filter_non_india_and_keep_posted_at():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "adzuna.com" in url:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "Python Engineer",
                            "description": "FastAPI in Bengaluru",
                            "created": "2026-12-01T07:00:00Z",
                            "redirect_url": "https://adzuna.in/job/1",
                            "salary_min": 1800000,
                            "salary_max": 2500000,
                            "company": {"display_name": "Acme India"},
                            "location": {"display_name": "Bengaluru, Karnataka"},
                        },
                        {
                            "title": "US Engineer",
                            "description": "San Francisco role",
                            "created": "2026-12-01T07:00:00Z",
                            "redirect_url": "https://adzuna.com/job/2",
                            "company": {"display_name": "US Corp"},
                            "location": {"display_name": "San Francisco, USA"},
                        },
                    ]
                },
            )
        if "jooble.org" in url:
            if b'"page": "1"' not in request.content and b'"page":"1"' not in request.content:
                return httpx.Response(200, json={"jobs": []})
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "title": "React Developer",
                            "company": "Flipkart",
                            "location": "Hyderabad",
                            "snippet": "Next.js & TypeScript",
                            "updated": "2026-12-01T09:30:00+00:00",
                            "link": "https://in.jooble.org/job/1",
                            "source": "Naukri",
                        }
                    ]
                },
            )
        if "jsearch.p.rapidapi.com" in url:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "employer_name": "Razorpay",
                            "job_publisher": "Naukri",
                            "job_title": "SDE 2",
                            "job_city": "Bengaluru",
                            "job_state": "KA",
                            "job_country": "IN",
                            "job_is_remote": False,
                            "job_apply_link": "https://www.naukri.com/job/123",
                            "job_description": "Python and Go backend",
                            "job_posted_at_datetime_utc": "2026-12-01T11:00:00.000Z",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        adzuna_jobs = await fetch_adzuna_india(client, "Python", "id", "key")
        jooble_jobs = await fetch_jooble_india(client, "React", "key")
        jsearch_jobs = await fetch_jsearch_india(client, "SDE", "key")

    assert len(adzuna_jobs) == 1
    assert adzuna_jobs[0]["company"] == "Acme India"
    assert adzuna_jobs[0]["posted_at"] == datetime(2026, 12, 1, 7, 0, 0)

    assert len(jooble_jobs) == 1
    assert jooble_jobs[0]["source_name"] == "Naukri"
    assert jooble_jobs[0]["posted_at"] == datetime(2026, 12, 1, 9, 30, 0)

    assert len(jsearch_jobs) == 1
    assert jsearch_jobs[0]["source_name"] == "Naukri"
    assert jsearch_jobs[0]["posted_at"] == datetime(2026, 12, 1, 11, 0, 0)


@pytest.mark.asyncio
async def test_job_service_sync_and_search_india_only():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    fake_collected = [
        {
            "company": "Zomato",
            "domain": "zomato.com",
            "source_name": "Naukri",
            "source_type": "API",
            "title": "Backend Engineer",
            "location": "Gurugram, India",
            "is_remote": False,
            "salary_min": 2000000,
            "salary_max": 3000000,
            "source_url": "https://www.naukri.com/zomato-backend",
            "description": "Python FastAPI PostgreSQL",
            "posted_at": datetime(2026, 12, 1, 12, 0, 0),
        },
        {
            "company": "ForeignCo",
            "domain": "foreign.com",
            "source_name": "Remote",
            "source_type": "API",
            "title": "US Backend",
            "location": "New York, USA",
            "is_remote": False,
            "source_url": "https://foreign.com/jobs/1",
            "description": "US only",
            "posted_at": datetime(2026, 12, 1, 12, 0, 0),
        },
    ]

    async with session_maker() as db:
        user = User(email="candidate@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        with patch(
            "app.modules.jobs.service.collect_all_india_jobs",
            new=AsyncMock(return_value=fake_collected),
        ):
            inserted = await JobService.sync_external_sources(db, query="Backend")
            assert inserted == 1

            # Running again deduplicates
            inserted_again = await JobService.sync_external_sources(db, query="Backend")
            assert inserted_again == 0

        jobs = await JobService.search_jobs(db, user=user, query="Zomato")
        synced_jobs = [j for j in jobs if j["title"] == "Backend Engineer"]
        assert len(synced_jobs) == 1
        assert synced_jobs[0]["location"] == "Gurugram, India"
        assert synced_jobs[0]["posted_at"] == "2026-12-01T12:00:00"

    await engine.dispose()


def test_matches_target_roles_filtering():
    roles = "Software Engineer, AI / ML Engineer"
    assert matches_target_roles("Software Engineer, Full-Stack", "", roles) is True
    assert matches_target_roles("Machine Learning & Backend Engineer", "", roles) is True
    assert matches_target_roles("Full-Stack AI Engineer", "", roles) is True
    assert matches_target_roles("Account Executive, Enterprise (Bengaluru, India)", "", roles) is False
    assert matches_target_roles("Accounts Payable Analyst", "", roles) is False
    assert matches_target_roles("Assistant Manager HR : HRBP", "", roles) is False


@pytest.mark.asyncio
async def test_tracker_create_applied_and_move_status():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="manasi@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        await JobService.ensure_seed_jobs(db)
        jobs = await JobService.search_jobs(db, user=user)
        target_job_id = jobs[0]["job_id"]

        created = await TrackerService.create_application(db, user, target_job_id, "APPLIED", "Applied on portal")
        assert created["status"] == "APPLIED"

        kanban = await TrackerService.get_kanban(db, user)
        assert len(kanban["APPLIED"]) == 1
        assert kanban["APPLIED"][0]["job_id"] == target_job_id

        await TrackerService.update_status(db, user, created["app_id"], new_status="ARCHIVE")
        kanban_after = await TrackerService.get_kanban(db, user)
        assert len(kanban_after["APPLIED"]) == 0
        assert len(kanban_after["ARCHIVE"]) == 1

        await TrackerService.update_status(db, user, created["app_id"], new_status="OFFER_RECEIVED")
        kanban_offer = await TrackerService.get_kanban(db, user)
        assert len(kanban_offer["OFFERED"]) == 1

        second_job_id = jobs[1]["job_id"]
        viewed = await TrackerService.create_application(db, user, second_job_id, "VIEWED", "Visited portal")
        assert viewed["status"] == "VIEWED"
        kanban_viewed = await TrackerService.get_kanban(db, user)
        assert len(kanban_viewed["VIEWED"]) == 1
        assert len(kanban_viewed["WISHLIST"]) == 0

        wishlisted = await TrackerService.update_status(db, user, viewed["app_id"], new_status="WISHLISTED")
        assert wishlisted["status"] == "WISHLIST"
        kanban_wish = await TrackerService.get_kanban(db, user)
        assert len(kanban_wish["WISHLIST"]) == 1
        assert len(kanban_wish["VIEWED"]) == 0

        # Choosing "No" in confirmation popup moves even a previously applied/offered job to VIEWED
        await TrackerService.update_status(db, user, viewed["app_id"], new_status="APPLIED")
        moved_to_viewed = await TrackerService.create_application(db, user, second_job_id, "VIEWED", "Viewed on portal")
        assert moved_to_viewed["status"] == "VIEWED"
        kanban_after_no = await TrackerService.get_kanban(db, user)
        assert len(kanban_after_no["VIEWED"]) == 1
        assert kanban_after_no["VIEWED"][0]["job_id"] == second_job_id

    await engine.dispose()


@pytest.mark.asyncio
async def test_pagination_auto_expiry_and_throttled_sync():
    from app.modules.jobs.service import _RECENT_SYNC_CACHE

    _RECENT_SYNC_CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="scale@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        await JobService.ensure_seed_jobs(db)
        # Add an old stale job (>90 days)
        db.add(
            Job(
                title="Legacy Java Developer",
                company_name="OldCorp",
                description="Java",
                location="Pune, India",
                source_url="https://example.in/old",
                source_platform="Naukri",
                deduplication_hash="oldhash123456789012345678901234",
                status="ACTIVE",
                posted_at=datetime.utcnow() - timedelta(days=100),
                synced_at=datetime.utcnow() - timedelta(days=100),
            )
        )
        await db.commit()

        closed = await JobService.expire_stale_jobs(db, days=90)
        assert closed == 1

        page1 = await JobService.search_jobs_paginated(
            db, user=user, page=1, page_size=4, auto_sync_if_low=False
        )
        page2 = await JobService.search_jobs_paginated(
            db, user=user, page=2, page_size=4, auto_sync_if_low=False
        )
        assert page1["total"] == len(SEED_JOBS)
        assert page1["total_pages"] == (len(SEED_JOBS) + 3) // 4
        assert len(page1["jobs"]) == 4
        assert len(page2["jobs"]) == 4
        assert page1["jobs"][0]["job_id"] != page2["jobs"][0]["job_id"]

        # Test throttled on-demand sync cooldown
        with patch(
            "app.modules.jobs.service.JobService.sync_external_sources",
            new=AsyncMock(return_value=1),
        ) as mocked_sync:
            first_call = await JobService._maybe_sync_on_demand(db, "Rust Developer")
            second_call = await JobService._maybe_sync_on_demand(db, "Rust Developer")
            assert first_call == 1
            assert second_call == 0
            assert mocked_sync.await_count == 1

    await engine.dispose()


@pytest.mark.asyncio
async def test_sulekha_and_quikr_openweb_fetchers_use_separate_key():
    seen_requests = []

    def openweb_handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(
            (
                str(request.url.host),
                str(request.url.path),
                request.headers.get("x-api-key", ""),
                request.headers.get("X-RapidAPI-Key", ""),
                request.url.params.get("query", ""),
                request.url.params.get("country", ""),
            )
        )
        q = request.url.params.get("query", "").lower()
        if "via sulekha" in q:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "jobs": [
                            {
                                "job_id": "sulekha-1",
                                "employer_name": "Zoho",
                                "job_publisher": "Sulekha.com",
                                "job_title": "Python Backend Developer",
                                "job_city": "Chennai",
                                "job_state": "TN",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.sulekha.com/jobs/zoho-python",
                                "job_description": "FastAPI PostgreSQL in Chennai",
                                "job_posted_at_datetime_utc": "2026-12-01T10:00:00.000Z",
                            },
                            {
                                "job_id": "sulekha-employer-2",
                                "employer_name": "SULEKHA",
                                "job_publisher": "WorkIndia",
                                "job_title": "Account Executive",
                                "job_city": "Hyderabad",
                                "job_state": "TS",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.workindia.in/jobs/account-exec",
                                "job_description": "Account executive role in Hyderabad, India",
                                "job_posted_at_datetime_utc": "2026-12-01T10:30:00.000Z",
                            },
                            {
                                "job_id": "non-sulekha-person",
                                "employer_name": "Sulekha Singhal",
                                "job_publisher": "Rockerstop",
                                "job_title": "Architect Draft",
                                "job_city": "Pune",
                                "job_state": "MH",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.rockerstop.com/jobs/1",
                                "job_description": "Pune India",
                                "job_posted_at_datetime_utc": "2026-12-01T10:30:00.000Z",
                            },
                            {
                                "job_id": "non-india-1",
                                "employer_name": "US Corp",
                                "job_publisher": "Sulekha",
                                "job_title": "Python Developer",
                                "job_city": "Austin",
                                "job_state": "TX",
                                "job_country": "US",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.sulekha.com/us-job",
                                "job_description": "Austin Texas office only",
                                "job_posted_at_datetime_utc": "2026-12-01T11:00:00.000Z",
                            },
                        ]
                    }
                },
            )
        if "via quikr" in q:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "jobs": [
                            {
                                "job_id": "quikr-1",
                                "employer_name": "Quikr",
                                "job_publisher": "Quikr",
                                "job_title": "QuikrJobs is hiring for Enterprise Sales",
                                "job_city": "Bengaluru",
                                "job_state": "KA",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.quikr.com/jobs/enterprise-sales",
                                "apply_options": [
                                    {"publisher": "Quikr", "apply_link": "https://www.quikr.com/jobs/enterprise-sales"}
                                ],
                                "job_description": "Enterprise B2B sales role in Bengaluru, India",
                                "job_posted_at_datetime_utc": "2026-12-01T12:00:00.000Z",
                            },
                            {
                                "job_id": "other-board-1",
                                "employer_name": "OtherCo",
                                "job_publisher": "Indeed",
                                "job_title": "Inside Sales Executive",
                                "job_city": "Mumbai",
                                "job_state": "MH",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://in.indeed.com/job/99",
                                "job_description": "Sales Mumbai India",
                                "job_posted_at_datetime_utc": "2026-12-01T12:00:00.000Z",
                            },
                        ]
                    }
                },
            )
        return httpx.Response(200, json={"data": {"jobs": []}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(openweb_handler)) as client:
        sulekha_jobs = await fetch_sulekha_india(client, "Python", "openweb-key-only")
        quikr_jobs = await fetch_quikr_india(client, "Sales", "openweb-key-only")

    # Separate OpenWebNinja host & x-api-key header (never uses X-RapidAPI-Key)
    assert all(req[0] == "api.openwebninja.com" for req in seen_requests)
    assert all(req[1] == "/jsearch/search-v2" for req in seen_requests)
    assert all(req[2] == "openweb-key-only" for req in seen_requests)
    assert all(req[3] == "" for req in seen_requests)
    assert all(req[5] == "in" for req in seen_requests)

    assert len(sulekha_jobs) == 2
    sulekha_titles = {j["title"]: j for j in sulekha_jobs}
    assert sulekha_titles["Python Backend Developer"]["source_name"] == "Sulekha"
    assert sulekha_titles["Python Backend Developer"]["source_url"] == "https://www.sulekha.com/jobs/zoho-python"
    assert sulekha_titles["Account Executive"]["source_name"] == "Sulekha"
    assert "Architect Draft" not in sulekha_titles

    # Dedicated QuikrJobs fetcher accepts Quikr/QuikrJobs India jobs only (ignores non-Quikr echoes)
    assert len(quikr_jobs) == 1
    assert quikr_jobs[0]["source_name"] == "QuikrJobs"
    assert quikr_jobs[0]["title"] == "QuikrJobs is hiring for Enterprise Sales"
    assert quikr_jobs[0]["source_url"] == "https://www.quikr.com/jobs/enterprise-sales"

    # Live-only: zero hardcoded SEED_JOBS entries for Sulekha or QuikrJobs
    seeded_sulekha = sum(1 for item in SEED_JOBS if item.get("source_name") == "Sulekha")
    seeded_quikr = sum(1 for item in SEED_JOBS if item.get("source_name") == "QuikrJobs")
    assert seeded_sulekha == 0
    assert seeded_quikr == 0

    # Filtering by source_filter="Sulekha" & source_filter="Quikr" works end-to-end
    from app.modules.jobs.service import _SEARCH_RESULTS_CACHE

    _SEARCH_RESULTS_CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="portals@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)
        with patch(
            "app.modules.jobs.service.collect_all_india_jobs",
            new=AsyncMock(return_value=[*sulekha_jobs, *quikr_jobs]),
        ):
            inserted = await JobService.sync_external_sources(db, query="Sales")
            assert inserted == 3

        sulekha_filtered = await JobService.search_jobs(db, user=user, source_filter="Sulekha")
        assert len(sulekha_filtered) == 2
        assert all(item["source_name"] == "Sulekha" for item in sulekha_filtered)

        quikr_filtered = await JobService.search_jobs(db, user=user, source_filter="Quikr")
        assert len(quikr_filtered) == 1
        assert all(item["source_name"] == "QuikrJobs" for item in quikr_filtered)
        assert "QuikrJobs is hiring for Enterprise Sales" in {j["title"] for j in quikr_filtered}

        # Even with saved tech target_role and match_roles=True, filtering by Sulekha or Quikr shows those portal jobs
        from app.modules.profiles.models import Profile

        db.add(
            Profile(
                user_id=user.user_id,
                target_role="Software Engineer, Backend Engineer",
                location="Bengaluru, India",
                yoe=3.0,
                skills=["Python"],
            )
        )
        await db.commit()
        _SEARCH_RESULTS_CACHE.clear()

        sulekha_with_swe_profile = await JobService.search_jobs(
            db, user=user, source_filter="Sulekha", match_roles=True
        )
        assert len(sulekha_with_swe_profile) == 2

        quikr_with_swe_profile = await JobService.search_jobs(
            db, user=user, source_filter="Quikr", match_roles=True
        )
        assert len(quikr_with_swe_profile) == 1

        # source_filter on collect_all_india_jobs routes solely to the requested portal
        mocked_http = httpx.AsyncClient(transport=httpx.MockTransport(openweb_handler))
        with patch("app.modules.jobs.aggregators.httpx.AsyncClient", return_value=mocked_http):
            quikr_only = await collect_all_india_jobs(
                query="jobs",
                openweb_jsearch_key="openweb-key-only",
                source_filter="Quikr",
            )
            assert len(quikr_only) == 1
            assert quikr_only[0]["source_name"] == "QuikrJobs"
    await engine.dispose()


@pytest.mark.asyncio
async def test_manpowergroup_services_india_fetcher_and_search():
    seen_requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(
            (
                str(request.url.host),
                str(request.url.path),
                request.headers.get("x-api-key", ""),
                request.headers.get("X-RapidAPI-Key", ""),
                request.url.params.get("query", ""),
                request.url.params.get("country", ""),
            )
        )
        q = request.url.params.get("query", "").lower()
        if "manpowergroup services india" in q:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "jobs": [
                            {
                                "job_id": "mpg-1",
                                "employer_name": "Manpowergroup Services India",
                                "job_publisher": "Shine",
                                "job_title": "Qa Project Lead",
                                "job_city": "Hyderabad",
                                "job_state": "TS",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.shine.com/jobs/qa-project-lead/manpowergroup-services-india/20053567",
                                "job_description": "QA Project Lead in Hyderabad India",
                                "job_posted_at_datetime_utc": "2026-12-22T08:00:00.000Z",
                            },
                            {
                                "job_id": "mpg-2",
                                "employer_name": "Manpowergroup Services India Private Limited",
                                "job_publisher": "Jooble",
                                "job_title": "Sales Promoter",
                                "job_city": None,
                                "job_state": None,
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://in.jooble.org/jdp/9149689625178987760",
                                "job_description": "Sales Promoter across India",
                                "job_posted_at_datetime_utc": "2026-12-22T09:00:00.000Z",
                            },
                            {
                                "job_id": "unrelated-manpower",
                                "employer_name": "Treasure Manpower Services",
                                "job_publisher": "Glassdoor",
                                "job_title": "HR Manager",
                                "job_city": "Ghaziabad",
                                "job_state": "UP",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.glassdoor.co.in/job/1",
                                "job_description": "HR Manager UP India",
                                "job_posted_at_datetime_utc": "2026-12-22T09:00:00.000Z",
                            },
                            {
                                "job_id": "non-india-mpg",
                                "employer_name": "ManpowerGroup",
                                "job_publisher": "Indeed",
                                "job_title": "US Recruiter",
                                "job_city": "Chicago",
                                "job_state": "IL",
                                "job_country": "US",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.indeed.com/job/us",
                                "job_description": "Chicago US only",
                                "job_posted_at_datetime_utc": "2026-12-22T09:00:00.000Z",
                            },
                        ]
                    }
                },
            )
        if "via manpowergroup" in q:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "jobs": [
                            {
                                "job_id": "mpg-1",
                                "employer_name": "Manpowergroup Services India",
                                "job_publisher": "Shine",
                                "job_title": "Qa Project Lead",
                                "job_city": "Hyderabad",
                                "job_state": "TS",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.shine.com/jobs/qa-project-lead/manpowergroup-services-india/20053567",
                                "job_description": "QA Project Lead in Hyderabad India",
                                "job_posted_at_datetime_utc": "2026-12-22T08:00:00.000Z",
                            },
                            {
                                "job_id": "mpg-3",
                                "employer_name": "ViHub",
                                "job_publisher": "Jooble",
                                "job_title": "Executive Jobs in ManpowerGroup - Chennai, Tamil Nadu, India",
                                "job_city": "Chennai",
                                "job_state": "TN",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://in.jooble.org/jdp/12345",
                                "job_description": "Chennai India",
                                "job_posted_at_datetime_utc": "2026-12-22T10:00:00.000Z",
                            },
                        ]
                    }
                },
            )
        return httpx.Response(200, json={"data": {"jobs": []}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        mpg_jobs = await fetch_manpowergroup_india(client, "jobs", "openweb-key-only")

    assert all(req[0] == "api.openwebninja.com" for req in seen_requests)
    assert all(req[2] == "openweb-key-only" for req in seen_requests)
    assert all(req[3] == "" for req in seen_requests)
    assert all(req[5] == "in" for req in seen_requests)

    # Keeps the 3 valid India ManpowerGroup listings, deduplicates mpg-1, drops US & unrelated firms
    assert len(mpg_jobs) == 3
    titles = {j["title"] for j in mpg_jobs}
    assert titles == {
        "Qa Project Lead",
        "Sales Promoter",
        "Executive Jobs in ManpowerGroup - Chennai, Tamil Nadu, India",
    }
    assert all(j["source_name"] == "ManpowerGroup India" for j in mpg_jobs)

    # Live-only: zero hardcoded SEED_JOBS entries for ManpowerGroup India
    assert sum(1 for item in SEED_JOBS if "manpower" in (item.get("source_name") or "").lower()) == 0

    from app.modules.jobs.service import _SEARCH_RESULTS_CACHE
    from app.modules.profiles.models import Profile

    _SEARCH_RESULTS_CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="mpg@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)
        db.add(
            Profile(
                user_id=user.user_id,
                target_role="Software Engineer",
                location="Hyderabad, India",
                yoe=3.0,
                skills=["Python"],
            )
        )
        await db.commit()
        with patch(
            "app.modules.jobs.service.collect_all_india_jobs",
            new=AsyncMock(return_value=mpg_jobs),
        ):
            inserted = await JobService.sync_external_sources(
                db, query="ManpowerGroup Services India", source_filter="ManpowerGroup"
            )
            assert inserted == 3

        filtered = await JobService.search_jobs(
            db, user=user, source_filter="ManpowerGroup", match_roles=True
        )
        assert len(filtered) == 3
        assert all(item["source_name"] == "ManpowerGroup India" for item in filtered)

        mocked_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("app.modules.jobs.aggregators.httpx.AsyncClient", return_value=mocked_http):
            routed = await collect_all_india_jobs(
                query="jobs",
                openweb_jsearch_key="openweb-key-only",
                source_filter="ManpowerGroup",
            )
            assert len(routed) == 3
            assert all(item["source_name"] == "ManpowerGroup India" for item in routed)
    await engine.dispose()
