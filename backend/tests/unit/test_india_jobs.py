"""Unit tests for India-only job aggregators, timestamp parsing, and JobService sync/search."""
import json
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
    fetch_apprenticeship_india,
    fetch_cielhr_india,
    fetch_jora_india,
    fetch_jsearch_india,
    fetch_jooble_india,
    fetch_jobhai_india,
    fetch_manpowergroup_india,
    fetch_michaelpage_india,
    fetch_ncs_india,
    fetch_placementindia_india,
    fetch_quikr_india,
    fetch_randstad_india,
    fetch_sulekha_india,
    fetch_teamlease_india,
    fetch_vahan_india,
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
    assert jooble_jobs[0]["source_name"] == "Jooble India"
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


@pytest.mark.asyncio
async def test_jobhai_india_fetcher_and_search():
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
        if "via jobhai" in q:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "jobs": [
                            {
                                "job_id": "jh-1",
                                "employer_name": "Fleetonclick India Private Limited",
                                "job_publisher": "Job Hai",
                                "job_title": "Recruiter",
                                "job_city": "Hyderabad",
                                "job_state": "TS",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.jobhai.com/recruiter-hr-admin-recruiter-job-in-fleetonclick-india-private-limited-1-jid",
                                "job_description": "Recruiter in Hyderabad India",
                                "job_posted_at_datetime_utc": "2026-12-23T08:00:00.000Z",
                            },
                            {
                                "job_id": "unrelated-portal",
                                "employer_name": "Other Firm",
                                "job_publisher": "Indeed",
                                "job_title": "Java Developer",
                                "job_city": "Pune",
                                "job_state": "MH",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://in.indeed.com/job/777",
                                "job_description": "Java Pune India",
                                "job_posted_at_datetime_utc": "2026-12-23T08:00:00.000Z",
                            },
                        ]
                    }
                },
            )
        if "telecaller" in q and "via job hai" in q:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "jobs": [
                            {
                                "job_id": "jh-1",
                                "employer_name": "Fleetonclick India Private Limited",
                                "job_publisher": "Job Hai",
                                "job_title": "Recruiter",
                                "job_city": "Hyderabad",
                                "job_state": "TS",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.jobhai.com/recruiter-hr-admin-recruiter-job-in-fleetonclick-india-private-limited-1-jid",
                                "job_description": "Recruiter in Hyderabad India",
                                "job_posted_at_datetime_utc": "2026-12-23T08:00:00.000Z",
                            },
                            {
                                "job_id": "jh-2",
                                "employer_name": "Arishtha Safety Products (india) Private Limited",
                                "job_publisher": "Google",
                                "job_title": "Customer Support Telecalling Executive",
                                "job_city": "Nagercoil",
                                "job_state": "TN",
                                "job_country": "IN",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.jobhai.com/customer-support-telecaller-telecalling-executive-job-2-jid",
                                "apply_options": [
                                    {
                                        "publisher": "Job Hai",
                                        "apply_link": "https://www.jobhai.com/customer-support-telecaller-telecalling-executive-job-2-jid",
                                    }
                                ],
                                "job_description": "Customer support role in Nagercoil, Tamil Nadu, India",
                                "job_posted_at_datetime_utc": "2026-12-23T09:00:00.000Z",
                            },
                            {
                                "job_id": "non-india-jh",
                                "employer_name": "Job Hai",
                                "job_publisher": "Job Hai",
                                "job_title": "Remote US Dispatcher",
                                "job_city": "Dallas",
                                "job_state": "TX",
                                "job_country": "US",
                                "job_is_remote": False,
                                "job_apply_link": "https://www.jobhai.com/us-role",
                                "job_description": "Dallas Texas US only",
                                "job_posted_at_datetime_utc": "2026-12-23T09:00:00.000Z",
                            },
                        ]
                    }
                },
            )
        return httpx.Response(200, json={"data": {"jobs": []}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        jh_jobs = await fetch_jobhai_india(client, "jobs", "openweb-key-only")

    assert all(req[0] == "api.openwebninja.com" for req in seen_requests)
    assert all(req[2] == "openweb-key-only" for req in seen_requests)
    assert all(req[3] == "" for req in seen_requests)
    assert all(req[5] == "in" for req in seen_requests)

    # Deduplicates jh-1 across queries, keeps 2 India Job Hai listings, drops Indeed/US rows
    assert len(jh_jobs) == 2
    assert {j["title"] for j in jh_jobs} == {
        "Recruiter",
        "Customer Support Telecalling Executive",
    }
    assert all(j["source_name"] == "Job Hai" for j in jh_jobs)
    assert sum(1 for item in SEED_JOBS if "job hai" in (item.get("source_name") or "").lower() or "jobhai" in (item.get("source_name") or "").lower()) == 0

    from app.modules.jobs.service import _SEARCH_RESULTS_CACHE
    from app.modules.profiles.models import Profile

    _SEARCH_RESULTS_CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="jobhai@example.in", password_hash="hashed")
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
            new=AsyncMock(return_value=jh_jobs),
        ):
            inserted = await JobService.sync_external_sources(
                db, query="jobs", source_filter="Job Hai"
            )
            assert inserted == 2

        for alias in ("Job Hai", "JobHai"):
            filtered = await JobService.search_jobs(
                db, user=user, source_filter=alias, match_roles=True
            )
            assert len(filtered) == 2
            assert all(item["source_name"] == "Job Hai" for item in filtered)

        mocked_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("app.modules.jobs.aggregators.httpx.AsyncClient", return_value=mocked_http):
            routed = await collect_all_india_jobs(
                query="jobs",
                openweb_jsearch_key="openweb-key-only",
                source_filter="JobHai",
            )
            assert len(routed) == 2
            assert all(item["source_name"] == "Job Hai" for item in routed)
    await engine.dispose()


@pytest.mark.asyncio
async def test_nine_new_india_portals_fetchers_and_routing():
    pi_html = """
    <html><body>
      <a href="https://www.placementindia.com/job-search/sales-jobs.htm">Sales</a>
      <div class="sjc-iteam" data-url="https://www.placementindia.com/job-detail/data-entry-siliguri-1.htm">
        <div class="sjci"><div class="sjci-heading">
          <a href="https://www.placementindia.com/job-detail/data-entry-siliguri-1.htm" class="job-name"><h3>Data Entry Executive</h3></a>
          <p class="job-cname">Komal Enterprise</p>
        </div>
        <ul class="sjci-need">
          <li><img src="/images/icon_exp.svg"> 0 - 2 yrs</li>
          <li><img src="/images/rupee.svg"> 3.5 Lac/Yr</li>
          <li><img src="/images/icon_location.svg"> <span>Siliguri</span></li>
        </ul>
        <div class="sk_list">Excel Typing</div>
        <div class="jobInner">Data entry operations</div>
        </div>
      </div>
      <div class="sjc-iteam" data-url="https://www.placementindia.com/job-detail/dubai-sales-2.htm">
        <div class="sjci"><div class="sjci-heading">
          <a href="https://www.placementindia.com/job-detail/dubai-sales-2.htm" class="job-name"><h3>Dubai Sales Rep</h3></a>
          <p class="job-cname">Gulf Co</p>
        </div>
        <ul class="sjci-need">
          <li><img src="/images/icon_location.svg"> <span>Dubai, UAE</span></li>
        </ul>
        </div>
      </div>
    </body></html>
    """
    mp_html = """
    <html><body>
      <div about="/job-detail/finance-lead/ref/1" class="job-tile search-job-tile">
        <div class="job-title"><h3><a href="/job-detail/finance-lead/ref/1">Finance Lead - Mumbai - Michael Page</a></h3></div>
        <div class="job-location">Mumbai</div>
        <div class="job-salary">INR2,250,000 - INR2,750,000 per year</div>
        <div class="job_advert__job-summary-text"><p>Lead corporate finance.</p></div>
        <div class="job_advert__job-desc-bullet-points"><ul><li>CA required</li></ul></div>
      </div>
    </body></html>
    """
    randstad_html = """
    <html><body>
      <div>
        <a href="/jobs/regional-manager_mumbai_abc/"><h3 data-locator-id="joblisting_jobcard_title">regional manager</h3></a>
        <ul>
          <li data-locator-id="joblisting_jobcard_location">tardeo, maharashtra</li>
          <li data-locator-id="joblisting_jobcard_jobtype">permanent</li>
        </ul>
        <div id="JPC-1-job-card-desc">Manage regional B2B accounts across India. Experience: 5+ Years</div>
      </div>
    </body></html>
    """
    tl_detail_html = """
    <html><head><script type="application/ld+json">
    {"@context":"http://schema.org/","@type":"JobPosting","title":"QA Engineer","datePosted":"2026-12-24T00:30:21+05:30",
     "description":"Automated testing in Hyderabad","hiringOrganization":{"name":"Client of TeamLease Digital"},
     "jobLocation":{"@type":"Place","address":{"addressLocality":"Hyderabad","addressRegion":"Telangana"}}}
    </script></head></html>
    """
    tl_cat_html = """
    <html><body>
      <div class="job-card" job_display_url="/jobs/accountant-pune-1">
        <b class="job_title">Accounts Executive</b>
        <div class="company-name">TeamLease Client</div>
        <div class="exp-loc-section">
          <span><img alt="experience"> 1 - 3 Yrs</span>
          <span><img alt="location"> Pune</span>
        </div>
      </div>
    </body></html>
    """
    vahan_detail_html = """
    <html><head><script type="application/ld+json">
    {"@context":"https://schema.org","@type":"JobPosting","title":"Delivery Boy Jobs in Mumbai at Zomato",
     "description":"Delivery role. ₹23k - ₹30k per month","datePosted":"2026-12-24",
     "hiringOrganization":{"@type":"Organization","name":"Zomato"},
     "jobLocation":{"@type":"Place","address":{"streetAddress":"Andheri West","addressLocality":"Mumbai","addressRegion":"Maharashtra"}}}
    </script></head></html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.apprenticeshipindia.gov.in" in url:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "app-1",
                            "name": "Draughtsman (Civil)",
                            "short_description": "Civil CAD drafting trainee",
                            "naps_benefit": True,
                            "stipend_from": 8200,
                            "stipend_upto": 10560,
                            "updated_at": "2026-12-24T05:00:00Z",
                            "course": {"name": "Draughtsman Civil"},
                            "establishment": {"establishment_name": "Sachdeva Architects"},
                            "locations": [{"location_name": "East Bhatia Nagar", "address": {"city": "Yamuna Nagar", "state": {"name": "Haryana"}}}],
                        }
                    ],
                    "meta": {"current_page": 1, "last_page": 1, "total": 1},
                },
            )
        if "placementindia.com/job-search/" in url:
            return httpx.Response(200, text=pi_html)
        if "placementindia.com/sitemap/" in url:
            return httpx.Response(200, text="<urlset></urlset>")
        if "michaelpage.co.in/jobs" in url:
            if "page=" in url:
                return httpx.Response(404, text="")
            return httpx.Response(200, text=mp_html)
        if "randstad.in/jobs/" in url:
            if "page-" in url:
                return httpx.Response(404, text="")
            return httpx.Response(200, text=randstad_html)
        if "teamleasedigital.com/sitemapactivejobs.xml" in url:
            return httpx.Response(200, text="<urlset><url><loc>https://www.teamleasedigital.com/jobs/qa-1</loc></url></urlset>")
        if "teamleasedigital.com/jobs/qa-1" in url:
            return httpx.Response(200, text=tl_detail_html)
        if url.rstrip("/").endswith("teamlease.com/jobs"):
            return httpx.Response(200, text='<a href="https://www.teamlease.com/accountant-jobs">Acc</a>')
        if "teamlease.com/accountant-jobs" in url:
            return httpx.Response(200, text=tl_cat_html)
        if "vahan.ai/jobs/sitemap-1.xml" in url:
            return httpx.Response(200, text="<urlset><url><loc>https://www.vahan.ai/jobs/zomato-delivery-boy-mumbai/</loc></url></urlset>")
        if "vahan.ai/jobs/zomato-delivery-boy-mumbai/" in url:
            return httpx.Response(200, text=vahan_detail_html)
        if "cielhr.zohorecruit.in" in url:
            return httpx.Response(200, json={"code": "success", "data": []})
        if "api.adzuna.com" in url:
            if request.url.path.endswith("/1"):
                return httpx.Response(
                    200,
                    json={
                        "results": [
                            {
                                "title": "React Native Developer",
                                "company": {"display_name": "CIEL HR Services"},
                                "location": {"display_name": "Bengaluru, Karnataka"},
                                "description": "Mobile developer role in Bengaluru",
                                "redirect_url": "https://www.adzuna.in/details/111",
                                "created": "2026-12-24T01:00:00Z",
                            },
                            {
                                "title": "Unrelated Firm",
                                "company": {"display_name": "Other Agency"},
                                "location": {"display_name": "Delhi"},
                                "description": "Should be ignored",
                                "redirect_url": "https://www.adzuna.in/details/222",
                            },
                        ]
                    },
                )
            return httpx.Response(200, json={"results": []})
        return httpx.Response(404, text="")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        app_jobs = await fetch_apprenticeship_india(client, max_pages=1)
        pi_jobs = await fetch_placementindia_india(client, max_category_pages=5, max_detail_urls=0)
        mp_jobs = await fetch_michaelpage_india(client, max_pages=2)
        rn_jobs = await fetch_randstad_india(client, max_pages=2)
        tl_jobs = await fetch_teamlease_india(client, max_sitemap_jobs=5, max_category_pages=5)
        vh_jobs = await fetch_vahan_india(client, max_detail_jobs=5)
        ciel_jobs = await fetch_cielhr_india(client, "id", "key")
        ncs_jobs = await fetch_ncs_india(client)
        jora_jobs = await fetch_jora_india(client)

    assert len(app_jobs) == 1 and app_jobs[0]["source_name"] == "Apprenticeship India"
    assert "India" in app_jobs[0]["location"]
    assert len(pi_jobs) == 1 and pi_jobs[0]["source_name"] == "Placement India"
    assert pi_jobs[0]["salary_min"] == 350000.0
    assert len(mp_jobs) == 1 and mp_jobs[0]["source_name"] == "Michael Page India"
    assert mp_jobs[0]["salary_min"] == 2250000.0 and mp_jobs[0]["salary_max"] == 2750000.0
    assert len(rn_jobs) == 1 and rn_jobs[0]["source_name"] == "Randstad India"
    assert rn_jobs[0]["min_yoe"] == 5
    assert len(tl_jobs) == 2 and all(j["source_name"] == "TeamLease" for j in tl_jobs)
    assert len(vh_jobs) == 1 and vh_jobs[0]["source_name"] == "Vahan"
    assert vh_jobs[0]["salary_min"] == 23000.0 and vh_jobs[0]["salary_max"] == 30000.0
    assert len(ciel_jobs) == 1 and ciel_jobs[0]["company"] == "CIEL HR Services"
    assert ncs_jobs == []
    assert jora_jobs == []

    # Verify routing including typo alias "Randstand" -> Randstad India and zero SEED_JOBS for new portals
    mocked_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with patch("app.modules.jobs.aggregators.httpx.AsyncClient", return_value=mocked_http):
        routed = await collect_all_india_jobs(query="jobs", source_filter="Randstand")
        assert len(routed) == 1 and routed[0]["source_name"] == "Randstad India"

    forbidden_seed_tokens = (
        "placement india",
        "teamlease",
        "randstad",
        "michael page",
        "ciel hr",
        "apprenticeship india",
        "vahan",
        "ncs",
        "jora",
    )
    for item in SEED_JOBS:
        src = (item.get("source_name") or "").lower()
        assert not any(tok in src for tok in forbidden_seed_tokens)


@pytest.mark.asyncio
async def test_all_india_portals_returns_all_non_remote_india_jobs():
    from app.modules.jobs.service import _SEARCH_RESULTS_CACHE
    from app.modules.profiles.models import Profile

    _SEARCH_RESULTS_CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    sample_jobs = [
        {
            "company": "NaukriCo",
            "domain": "naukrico.in",
            "source_name": "Naukri",
            "source_type": "API",
            "title": "Sales Executive",
            "location": "Pune, India",
            "is_remote": False,
            "source_url": "https://www.naukri.com/sales-1",
            "description": "Field sales in Pune, India",
        },
        {
            "company": "PlacementCo",
            "domain": "placementindia.com",
            "source_name": "Placement India",
            "source_type": "FEED",
            "title": "Accounts Officer",
            "location": "Delhi, India",
            "is_remote": False,
            "source_url": "https://www.placementindia.com/job-detail/acc-1.htm",
            "description": "Tally & GST accounting in Delhi, India",
        },
        {
            "company": "VahanCo",
            "domain": "vahan.ai",
            "source_name": "Vahan",
            "source_type": "FEED",
            "title": "Delivery Partner",
            "location": "Hyderabad, India",
            "is_remote": False,
            "source_url": "https://vahan.ai/jobs/del-1/",
            "description": "Logistics partner in Hyderabad, India",
        },
        {
            "company": "PortalCo",
            "domain": "portalco.in",
            "source_name": "Company Career Portal",
            "source_type": "FEED",
            "title": "HR Coordinator",
            "location": "Bengaluru, India",
            "is_remote": False,
            "source_url": "https://careers.portalco.in/hr-1",
            "description": "People operations in Bengaluru, India",
        },
        {
            "company": "RemoteIndiaCo",
            "domain": "remoteindia.io",
            "source_name": "Michael Page India",
            "source_type": "FEED",
            "title": "Remote Marketing Director",
            "location": "Remote, India",
            "is_remote": True,
            "source_url": "https://www.michaelpage.co.in/remote-1",
            "description": "100% remote India",
        },
        {
            "company": "GlobalBoard",
            "domain": "global.io",
            "source_name": "Himalayas Remote",
            "source_type": "API",
            "title": "Remote DevOps Engineer",
            "location": "Worldwide",
            "is_remote": True,
            "source_url": "https://himalayas.app/jobs/1",
            "description": "Remote anywhere",
        },
        {
            "company": "USOnSite",
            "domain": "usonsite.com",
            "source_name": "Indeed",
            "source_type": "API",
            "title": "Warehouse Clerk",
            "location": "Dallas, TX, USA",
            "is_remote": False,
            "source_url": "https://www.indeed.com/job/us-1",
            "description": "Dallas onsite only",
        },
    ]

    async with session_maker() as db:
        user = User(email="allindia@example.in", password_hash="hashed")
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
            new=AsyncMock(return_value=sample_jobs),
        ):
            # Sync with remote India + non-India stripped by collect/sync or mixed manually
            inserted = await JobService.sync_external_sources(db, query="jobs")
            assert inserted >= 4

        # Add a remote India listing + Global Remote listing directly to test exclusion
        await JobService.ensure_seed_jobs(db)

        all_india_explicit = await JobService.search_jobs_paginated(
            db,
            user=user,
            source_filter="All India Portals",
            match_roles=True,
            remote=True,
            india_only=False,
            page_size=50,
            auto_sync_if_low=False,
        )
        expected_non_remote_titles = {"Sales Executive", "Accounts Officer", "Delivery Partner", "HR Coordinator"}
        returned_titles = {j["title"] for j in all_india_explicit["jobs"]}
        assert expected_non_remote_titles.issubset(returned_titles)
        assert all(j["is_remote"] is False for j in all_india_explicit["jobs"])
        assert "Warehouse Clerk" not in returned_titles
        assert "Remote Marketing Director" not in returned_titles
        assert "Remote DevOps Engineer" not in returned_titles

        # Explore default mode (remote=False, match_roles=False) matches identical non-remote India set
        explore_default = await JobService.search_jobs_paginated(
            db,
            user=user,
            remote=False,
            india_only=True,
            match_roles=False,
            page_size=50,
            auto_sync_if_low=False,
        )
        assert explore_default["total"] == all_india_explicit["total"]

        # Dropdown aliases like Company Portals and Naukri return their non-tech jobs cleanly
        cp_res = await JobService.search_jobs_paginated(
            db, user=user, source_filter="Company Portals", match_roles=True, auto_sync_if_low=False
        )
        assert "HR Coordinator" in {j["title"] for j in cp_res["jobs"]}

        naukri_res = await JobService.search_jobs_paginated(
            db, user=user, source_filter="Naukri", match_roles=True, auto_sync_if_low=False
        )
        assert "Sales Executive" in {j["title"] for j in naukri_res["jobs"]}

    await engine.dispose()


def test_is_india_job_diacritics_and_extended_cities():
    assert is_india_job("Hyderābād") is True
    assert is_india_job("Gāndhīnagar") is True
    assert is_india_job("Farīdābād") is True
    assert is_india_job("Calcutta") is True
    assert is_india_job("Sahibzada Ajit Singh Nagar, Punjab") is True
    assert is_india_job("Vijayawada, Andhra Pradesh") is True
    assert is_india_job("Ghaziabad") is True
    assert is_india_job("Dehradun") is True
    assert is_india_job("Shillong, Meghalaya") is True
    assert is_india_job("kanchipuram") is True
    assert is_india_job("Panchkula") is True
    assert is_india_job("IN") is True

    assert is_india_job("Indianapolis, IN") is False
    assert is_india_job("Evansville, IN") is False
    assert is_india_job("Niagara, Canada") is False
    assert is_india_job("Berlin, Germany") is False
    assert is_india_job("London, UK") is False


@pytest.mark.asyncio
async def test_normalized_portal_counts_and_large_sql_scaling():
    from app.modules.jobs.service import _PORTAL_COUNTS_CACHE, _SEARCH_RESULTS_CACHE, make_dedup_hash
    from app.modules.profiles.models import Profile

    _SEARCH_RESULTS_CACHE.clear()
    _PORTAL_COUNTS_CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="norm@example.in", password_hash="hashed")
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

        base_summary = await JobService.get_portal_sources_summary(db, user)
        base_ind = {item["value"]: item["count"] for item in base_summary["india_portals"]}
        base_rem = {item["value"]: item["count"] for item in base_summary["remote_portals"]}

        now = datetime.utcnow()
        fixtures = [
            ("JobHai", "Telecaller Executive", "Hyderābād", False, 1),
            ("Job Hai", "Field Coordinator", "Calcutta", False, 2),
            ("Hirist", "Backend Python Dev", "Bengaluru, India", False, 3),
            ("hirist.com", "Frontend React Dev", "Ghaziabad", False, 4),
            ("LinkedIn", "Product Designer", "Mumbai, India", False, 5),
            ("LinkedIn India", "QA Lead", "Farīdābād", False, 6),
            ("adsolave.monster.com", "Associate Analyst", "Chennai, India", False, 7),
            ("zoho.com", "Member Technical Staff", "Chennai, India", False, 8),
            ("Arbeitnow", "Backend Dev Europe", "Berlin, Germany", False, 9),
            ("Arbeitnow", "Fullstack Remote India", "Remote, India", True, 10),
            ("WeWorkRemotely", "Remote Support Lead", "Remote - Worldwide", True, 11),
            ("We Work Remotely", "Remote DevOps", "Anywhere in the World", True, 12),
            ("Remote OK", "Remote Engineer", "Remote", True, 13),
            ("RemoteOK", "Remote Designer", "Worldwide", True, 14),
            ("Internshala", "WFH Content Writer", "Work from home", True, 15),
        ]
        for idx, (sp, title, loc, is_rem, hrs) in enumerate(fixtures):
            db.add(
                Job(
                    title=title,
                    company_name=f"Comp{idx}",
                    description=f"{title} in {loc}",
                    location=loc,
                    is_remote=is_rem,
                    min_yoe=1,
                    source_url=f"https://example.in/j/{idx}",
                    source_platform=sp,
                    deduplication_hash=make_dedup_hash(f"Comp{idx}", title, loc),
                    status="ACTIVE",
                    posted_at=now - timedelta(hours=hrs),
                    synced_at=now,
                )
            )
        await db.commit()
        _PORTAL_COUNTS_CACHE.clear()
        _SEARCH_RESULTS_CACHE.clear()

        summary = await JobService.get_portal_sources_summary(db, user)
        ind_map = {item["value"]: item["count"] for item in summary["india_portals"]}
        rem_map = {item["value"]: item["count"] for item in summary["remote_portals"]}

        intl_map = {item["value"]: item["count"] for item in summary["international_portals"]}

        assert sum(ind_map.values()) == summary["all_india_count"]
        assert sum(rem_map.values()) == summary["all_remote_count"]
        assert sum(intl_map.values()) == summary["all_international_count"]
        assert ind_map["Job Hai"] - base_ind["Job Hai"] == 2
        assert ind_map["Hirist"] - base_ind["Hirist"] == 2
        assert ind_map["LinkedIn India"] - base_ind["LinkedIn India"] == 2
        assert ind_map["Company Career"] - base_ind["Company Career"] == 2
        assert "Arbeitnow" not in ind_map
        assert rem_map["Arbeitnow Remote"] - base_rem["Arbeitnow Remote"] == 1
        assert intl_map["Arbeitnow International"] == 1  # Berlin Europe stays International
        assert rem_map["We Work Remotely"] - base_rem["We Work Remotely"] == 2
        assert rem_map["RemoteOK"] - base_rem["RemoteOK"] == 2
        assert rem_map["Internshala Remote"] - base_rem["Internshala Remote"] == 1
        assert rem_map["Other Remote Portals"] - base_rem["Other Remote Portals"] == 0

        # Querying Job Hai catches both "JobHai" and "Job Hai"
        jh_res = await JobService.search_jobs_paginated(
            db, user=user, source_filter="Job Hai", remote=False, match_roles=False, auto_sync_if_low=False
        )
        assert jh_res["total"] == ind_map["Job Hai"]
        assert {j["title"] for j in jh_res["jobs"]} == {"Telecaller Executive", "Field Coordinator"}

        # Querying Company Career catches direct company domains (adsolave.monster.com + zoho.com)
        cp_res = await JobService.search_jobs_paginated(
            db, user=user, source_filter="Company Career", remote=False, match_roles=False, auto_sync_if_low=False
        )
        assert cp_res["total"] == ind_map["Company Career"]
        cp_titles = {j["title"] for j in cp_res["jobs"]}
        assert {"Associate Analyst", "Member Technical Staff"}.issubset(cp_titles)

        # Force large-scale SQL pagination mode (_SMALL_EXACT_FILTER_LIMIT=2) & verify complete un-truncated totals and paging
        with patch("app.modules.jobs.service._SMALL_EXACT_FILTER_LIMIT", 2), patch(
            "app.modules.jobs.service._LARGE_SQL_SCORE_WINDOW", 2
        ):
            _SEARCH_RESULTS_CACHE.clear()
            p1 = await JobService.search_jobs_paginated(
                db, user=user, remote=False, india_only=True, match_roles=False, page=1, page_size=3, auto_sync_if_low=False
            )
            p2 = await JobService.search_jobs_paginated(
                db, user=user, remote=False, india_only=True, match_roles=False, page=2, page_size=3, auto_sync_if_low=False
            )
            p3 = await JobService.search_jobs_paginated(
                db, user=user, remote=False, india_only=True, match_roles=False, page=3, page_size=3, auto_sync_if_low=False
            )
            assert p1["total"] == summary["all_india_count"]
            assert p2["total"] == summary["all_india_count"]
            assert p3["total"] == summary["all_india_count"]
            assert len(p1["jobs"]) == 3 and len(p2["jobs"]) == 3 and len(p3["jobs"]) == 3
            all_ids = {j["job_id"] for j in p1["jobs"] + p2["jobs"] + p3["jobs"]}
            assert len(all_ids) == 9

            rem_all = await JobService.search_jobs_paginated(
                db, user=user, source_filter="Global Remote", page=1, page_size=10, auto_sync_if_low=False
            )
            assert rem_all["total"] == summary["all_remote_count"]

            all_combined = await JobService.search_jobs_paginated(
                db, user=user, source_filter="All Jobs", match_roles=True, remote=False, india_only=True, page=1, page_size=10, auto_sync_if_low=False
            )
            assert all_combined["total"] == summary["all_jobs_count"]
            assert all_combined["total"] >= summary["all_india_count"] + summary["all_remote_count"]

    await engine.dispose()


@pytest.mark.asyncio
async def test_fetch_timesjobs_fresher_variations_and_portal_mapping():
    from app.modules.jobs.india_portals import fetch_timesjobs_fresher
    from app.modules.jobs.portals import (
        canonicalize_raw_source,
        is_international_portal_filter,
        is_remote_portal_filter,
        resolve_portal_def,
    )

    def tj_handler(request: httpx.Request) -> httpx.Response:
        path = str(request.url.path)
        if path == "/search/api/v1/search/jobs/stats/functional-area":
            return httpx.Response(200, json={"success": True, "data": {"stats": [{"name": "Freshers", "count": 4}]}})
        if path == "/search/api/v1/search/jobs/facet":
            return httpx.Response(200, json={"facets": {"ExperienceCode": [{"value": "0", "count": 2}]}})
        if path == "/job-api/api/jobs/public/tj-101":
            return httpx.Response(
                200,
                json={
                    "jobId": 101,
                    "description": "<p>Full Python & SQL Graduate Trainee onboarding program.</p>",
                    "skills": "Python, SQL, REST APIs",
                    "postedAt": "2026-12-27T12:00:00",
                },
            )
        if path == "/search/api/v1/search/jobs/list":
            payload = json.loads(request.content.decode("utf-8"))
            exp = payload.get("experience", "")
            kw = payload.get("keyword", "")
            if exp == "0":
                return httpx.Response(
                    200,
                    json={
                        "total": 8,
                        "jobs": [
                            {
                                "jobId": "tj-101",
                                "title": "Graduate Engineer Trainee",
                                "company": "Acme India",
                                "location": "Erode",
                                "jobType": "On-site",
                                "experienceFrom": 0,
                                "experienceTo": 1,
                                "lowSalary": -1,
                                "highSalary": -1,
                                "currency": "INR",
                                "skills": "Python",
                                "jobFunction": "IT Software",
                                "description": "Fresher 0-1 yr role",
                                "postDate": "2026-12-27",
                                "jobDetailUrl": "https://www.timesjobs.com/job-detail/get-101",
                            },
                            {
                                "jobId": "tj-102",
                                "title": "Campus-Trainee",
                                "company": "HCL Technologies",
                                "location": "Remote",
                                "jobType": "On-site",
                                "experienceFrom": 0,
                                "experienceTo": 2,
                                "lowSalary": 3.5,
                                "highSalary": 5.0,
                                "currency": "INR",
                                "skills": "Communication",
                                "jobFunction": "HR",
                                "description": "Remote fresher opening",
                                "postDate": "2026-12-26",
                                "jobDetailUrl": "https://www.timesjobs.com/job-detail/campus-102",
                            },
                            {
                                "jobId": "tj-103",
                                "title": "Software Development Intern",
                                "company": "GlobalTech",
                                "location": "United States of America (USA)",
                                "jobType": "On-site",
                                "experienceFrom": 0,
                                "experienceTo": 3,
                                "lowSalary": -1,
                                "highSalary": -1,
                                "currency": "USD",
                                "description": "0 to 3 years early career intern",
                                "postDate": "2026-12-25",
                                "jobDetailUrl": "https://www.timesjobs.com/job-detail/intern-103",
                            },
                            {
                                "jobId": "tj-104a",
                                "title": "Trust & Safety Associate",
                                "company": "Accenture",
                                "location": "Navi Mumbai",
                                "jobType": "On-site",
                                "experienceFrom": 0,
                                "experienceTo": 2,
                                "description": "Workplace facilities operations",
                                "postDate": "2026-12-25",
                                "jobDetailUrl": "https://www.timesjobs.com/job-detail/acc-104a",
                            },
                            {
                                "jobId": "tj-104b",
                                "title": "Trust & Safety Associate",
                                "company": "Accenture",
                                "location": "Navi Mumbai",
                                "jobType": "On-site",
                                "experienceFrom": 0,
                                "experienceTo": 2,
                                "description": "Order to cash workflow associate",
                                "postDate": "2026-12-25",
                                "jobDetailUrl": "https://www.timesjobs.com/job-detail/acc-104b",
                            },
                            {
                                "jobId": "tj-bad-senior",
                                "title": "Senior Software Engineer",
                                "company": "SomeCo",
                                "location": "Bengaluru",
                                "experienceFrom": 0,
                                "experienceTo": 2,
                                "description": "Backend lead role",
                                "postDate": "2026-12-25",
                            },
                            {
                                "jobId": "tj-bad-range",
                                "title": "Associate Consultant",
                                "company": "SomeCo",
                                "location": "Pune",
                                "experienceFrom": 0,
                                "experienceTo": 10,
                                "description": "0 to 10 years consultant role",
                                "postDate": "2026-12-25",
                            },
                            {
                                "jobId": "tj-bad-desc",
                                "title": "Back Office Executive",
                                "company": "SomeCo",
                                "location": "Ghaziabad",
                                "experienceFrom": 0,
                                "experienceTo": 3,
                                "description": "Purchase executive 2 - 4 Yr required",
                                "postDate": "2026-12-25",
                            },
                        ],
                    },
                )
            if kw == "fresher":
                return httpx.Response(
                    200,
                    json={
                        "total": 3,
                        "jobs": [
                            {
                                "jobId": "tj-bad-exp1",
                                "title": "Support Engineer",
                                "company": "OnePlus",
                                "location": "Mumbai",
                                "experienceFrom": 1,
                                "experienceTo": 3,
                                "description": "1 to 3 years support",
                                "postDate": "2026-12-25",
                            },
                            {
                                "jobId": "tj-bad-exp3",
                                "title": "Delivery Engineer",
                                "company": "ThreePlus",
                                "location": "Delhi",
                                "experienceFrom": 3,
                                "experienceTo": 5,
                                "description": "3-5 years experience",
                                "postDate": "2026-12-25",
                            },
                            {
                                "jobId": "tj-bad-get",
                                "title": "Data Entry - get started today",
                                "company": "TestCo",
                                "location": "Noida",
                                "experienceFrom": None,
                                "experienceTo": None,
                                "description": "General clerical posting",
                                "postDate": "2026-12-25",
                            },
                        ],
                    },
                )
            if kw == "intern":
                return httpx.Response(
                    200,
                    json={
                        "total": 1,
                        "jobs": [
                            {
                                "jobId": "tj-999",
                                "title": "Senior Internal Audit Director",
                                "company": "LegacyBank",
                                "location": "Mumbai",
                                "experienceFrom": 10,
                                "experienceTo": 15,
                                "description": "Manage internal audit controls",
                                "postDate": "2026-12-25",
                                "jobDetailUrl": "https://www.timesjobs.com/job-detail/dir-999",
                            }
                        ],
                    },
                )
            return httpx.Response(200, json={"total": 0, "jobs": []})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(tj_handler)) as client:
        all_items = await fetch_timesjobs_fresher(
            client, india_only=False, discover_facets=True, enrich_details=True
        )
        india_items = await fetch_timesjobs_fresher(
            client, india_only=True, discover_facets=False, enrich_details=False
        )

    assert len(all_items) == 5
    ext_ids = {it.get("external_id") for it in all_items}
    assert {"tj-104a", "tj-104b"}.issubset(ext_ids)
    assert "tj-bad-senior" not in ext_ids
    assert "tj-bad-range" not in ext_ids
    assert "tj-bad-desc" not in ext_ids
    assert "tj-bad-exp1" not in ext_ids
    assert "tj-bad-exp3" not in ext_ids
    assert "tj-bad-get" not in ext_ids
    assert "tj-999" not in ext_ids
    by_title = {it["title"]: it for it in all_items}
    assert "Senior Internal Audit Director" not in by_title  # expFrom=10 + "internal" rejected
    assert by_title["Graduate Engineer Trainee"]["location"] == "Erode, India"
    assert by_title["Graduate Engineer Trainee"]["salary_min"] is None
    assert "Python & SQL Graduate Trainee onboarding program" in by_title["Graduate Engineer Trainee"]["description"]
    assert by_title["Campus-Trainee"]["is_remote"] is True
    assert by_title["Campus-Trainee"]["salary_min"] == 350000.0
    assert by_title["Campus-Trainee"]["salary_max"] == 500000.0
    assert by_title["Software Development Intern"]["min_yoe"] == 0
    assert len(india_items) == 3
    assert any(it["title"] == "Graduate Engineer Trainee" for it in india_items)

    # Portal normalization handles India, Remote, and International TimesJobs slices without filter collision
    assert is_remote_portal_filter("TimesJobs") is False
    assert is_remote_portal_filter("TimesJobs Remote") is True
    assert is_international_portal_filter("TimesJobs") is False
    assert is_international_portal_filter("International TimesJobs") is True
    assert is_international_portal_filter("All International") is True
    assert canonicalize_raw_source("TimesJobs", is_remote=False, is_india=True) == "TimesJobs"
    assert canonicalize_raw_source("TimesJobs", is_remote=False, is_india=False) == "International TimesJobs"
    assert canonicalize_raw_source("TimesJobs", is_remote=True) == "TimesJobs Remote"
    assert resolve_portal_def("TimesJobs", False).value == "TimesJobs"
    assert resolve_portal_def("TimesJobs Remote", True).value == "TimesJobs Remote"
    assert resolve_portal_def("International TimesJobs", False, True).value == "International TimesJobs"

    # Verify DB summary and paginated search isolate India vs Remote vs International TimesJobs cleanly
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as db:
        user = User(email="intl-test@example.com", password_hash="x", role="CANDIDATE", status="ACTIVE")
        db.add(user)
        await db.flush()
        for idx, item in enumerate(all_items):
            db.add(
                Job(
                    title=item["title"],
                    company_name=item["company"],
                    description=item["description"],
                    location=item["location"],
                    is_remote=item["is_remote"],
                    min_yoe=item["min_yoe"],
                    source_platform="TimesJobs",
                    source_url=item["source_url"],
                    deduplication_hash=f"tj-split-{idx}",
                    status="ACTIVE",
                )
            )
        await db.commit()

        summary = await JobService.get_portal_sources_summary(db, user)
        ind_map = {x["value"]: x["count"] for x in summary["india_portals"]}
        rem_map = {x["value"]: x["count"] for x in summary["remote_portals"]}
        intl_map = {x["value"]: x["count"] for x in summary["international_portals"]}

        assert ind_map["TimesJobs"] == 3
        assert rem_map["TimesJobs Remote"] == 1
        assert intl_map["International TimesJobs"] == 1

        intl_res = await JobService.search_jobs_paginated(
            db,
            user=user,
            source_filter="International TimesJobs",
            remote=False,
            india_only=False,
            match_roles=False,
            auto_sync_if_low=False,
        )
        assert intl_res["total"] == 1
        assert intl_res["jobs"][0]["title"] == "Software Development Intern"

        all_intl_res = await JobService.search_jobs_paginated(
            db,
            user=user,
            source_filter="All International",
            remote=False,
            india_only=False,
            match_roles=False,
            auto_sync_if_low=False,
        )
        assert all_intl_res["total"] == summary["all_international_count"]
    await engine.dispose()


@pytest.mark.asyncio
async def test_fetch_unstop_and_internshala_fresher_filters():
    from app.modules.jobs.india_portals import fetch_internshala_fresher, fetch_unstop_fresher
    from app.modules.jobs.portals import canonicalize_raw_source

    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if "unstop.com/api/public/opportunity/search-result" in url_str:
            opp = request.url.params.get("opportunity", "")
            if opp == "jobs":
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "last_page": 1,
                            "data": [
                                {
                                    "id": 901,
                                    "title": "Junior Backend Engineer",
                                    "public_url": "jobs/junior-backend-901",
                                    "organisation": {"name": "TechNova"},
                                    "jobDetail": {
                                        "locations": ["Bengaluru"],
                                        "type": "in_office",
                                        "min_experience": 0,
                                        "max_experience": 2,
                                        "min_salary": 450000,
                                        "max_salary": 600000,
                                        "pay_in": "annually",
                                        "not_disclosed": False,
                                    },
                                    "required_skills": [{"skill_name": "Python"}, {"skill_name": "FastAPI"}],
                                    "filters": [{"name": "Fresher"}],
                                    "approved_date": "2026-12-27T10:00:00Z",
                                },
                                {
                                    "id": 902,
                                    "title": "Experienced Lead",
                                    "public_url": "jobs/experienced-902",
                                    "organisation": {"name": "BigCo"},
                                    "jobDetail": {
                                        "locations": ["Pune"],
                                        "min_experience": 3,
                                        "max_experience": 6,
                                    },
                                },
                            ],
                        }
                    },
                )
            return httpx.Response(
                200,
                json={
                    "data": {
                        "last_page": 1,
                        "data": [
                            {
                                "id": 903,
                                "title": "Data Science",
                                "public_url": "internships/data-science-903",
                                "organisation": {"name": "InsightAI"},
                                "jobDetail": {
                                    "locations": ["Hyderabad"],
                                    "type": "wfh",
                                    "min_salary": 15000,
                                    "max_salary": 20000,
                                    "pay_in": "monthly",
                                    "not_disclosed": False,
                                },
                            }
                        ],
                    }
                },
            )
        if "internshala.com/fresher-jobs/" in url_str:
            return httpx.Response(
                200,
                text="""
                <div>10 Total Fresher Jobs</div>
                <div class="individual_internship" internshipid="501" data-href="/job/detail/sde-501">
                  <h2 class="job-internship-name"><a id="job_title" href="/job/detail/sde-501">Graduate Software Trainee</a></h2>
                  <p class="company-name">StartScale</p>
                  <div class="locations"><a>Chennai</a></div>
                  <div class="row-1-item">₹ 4,00,000 /year</div>
                  <div class="row-1-item">No experience required</div>
                  <span class="job_skill">Python</span>
                  <div class="status-success">2 days ago</div>
                </div>
                <div class="individual_internship" internshipid="502" data-href="/job/detail/sr-502">
                  <h2 class="job-internship-name"><a id="job_title" href="/job/detail/sr-502">Ops Coordinator</a></h2>
                  <p class="company-name">OldCorp</p>
                  <div class="locations"><a>Delhi</a></div>
                  <div class="row-1-item">2 - 4 years experience</div>
                </div>
                """,
            )
        if "internshala.com/internships/" in url_str:
            return httpx.Response(
                200,
                text="""
                <div>10 Total Internships</div>
                <div class="individual_internship" internshipid="601" data-href="/internship/detail/ui-601">
                  <h2 class="job-internship-name"><a id="job_title" href="/internship/detail/ui-601">UI Design</a></h2>
                  <p class="company-name">StudioX</p>
                  <div class="locations"><a>Work From Home</a></div>
                  <div class="row-1-item">₹ 10,000 - 15,000 /month</div>
                </div>
                """,
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        unstop_items = await fetch_unstop_fresher(client, max_pages_per_type=1)
        intern_items = await fetch_internshala_fresher(client, max_pages_per_section=1)

    assert len(unstop_items) == 2  # excludes min_experience=3 Lead
    assert unstop_items[0]["source_name"] == "Unstop"
    assert unstop_items[0]["min_yoe"] == 0
    assert unstop_items[1]["title"] == "Data Science Internship"
    assert unstop_items[1]["is_remote"] is True
    assert unstop_items[1]["salary_min"] == 180000.0  # 15k/mo annualized

    assert len(intern_items) == 2  # excludes 2-4 years listing
    assert intern_items[0]["source_name"] == "Internshala"
    assert intern_items[0]["location"] == "Chennai, India"
    assert intern_items[0]["salary_min"] == 400000.0
    assert intern_items[1]["title"] == "UI Design Internship"
    assert intern_items[1]["is_remote"] is True
    assert intern_items[1]["salary_min"] == 120000.0  # 10k/mo annualized
    assert canonicalize_raw_source("Unstop", is_remote=False) == "Unstop"
