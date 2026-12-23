"""Unit tests for strictly-remote global job aggregation, accuracy filters, and Global Remote UI search/sync."""
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.jobs.aggregators import (
    collect_all_remote_jobs,
    is_strictly_remote_job,
)
from app.modules.jobs.service import JobService
from app.modules.profiles.models import Profile


def test_is_strictly_remote_job_rejects_hybrid_onsite_and_false_positives():
    # Genuine remote postings
    assert is_strictly_remote_job("Backend Engineer", "Remote - Worldwide", "100% remote Python role") is True
    assert is_strictly_remote_job("Designer", "Remote (US)", "Work remotely; no in-office days", trusted_remote_board=True) is True
    assert is_strictly_remote_job("Staff Engineer", "Anywhere", "Not a hybrid role; zero on-site requirements", trusted_remote_board=False) is True

    # Reject hybrid / onsite / in-office / relocation across both trusted and untrusted boards
    assert is_strictly_remote_job("Full-Stack AI Engineer", "Hyderabad, India (Hybrid)", "React FastAPI", trusted_remote_board=True) is False
    assert is_strictly_remote_job("Remote Backend Engineer", "Austin, TX", "3 days a week in office expected", trusted_remote_board=True) is False
    assert is_strictly_remote_job("Product Manager (On-Site)", "Remote", "Great role", trusted_remote_board=True) is False
    assert is_strictly_remote_job("QA Lead", "Remote", "Must relocate to Berlin after 3 months", trusted_remote_board=False) is False
    assert is_strictly_remote_job("Engineer", "London", "This role is not remote.", trusted_remote_board=True) is False

    # Reject false-compound "remote" words and mobile/field/driving roles on general boards
    assert is_strictly_remote_job("Automotive Keyless Remote Technician", "Chicago, IL", "Install keyless remote starters in shop") is False
    assert is_strictly_remote_job("Remote Sensing Analyst", "Denver, CO", "Analyze satellite telemetry at Denver HQ") is False
    assert is_strictly_remote_job("Software Engineer", "San Francisco, CA", "Great onsite engineering culture") is False
    assert is_strictly_remote_job("Occupational Therapist | Mobile & WFH | Company Car", "Remote - Logan", "Mobile clinician") is False
    assert is_strictly_remote_job("Home health WFH", "Remote - India", "Home health visits") is False
    assert is_strictly_remote_job("Remote Tractor Operator", "Remote - Victoria", "Operate agricultural tractors without cab") is False


@pytest.mark.asyncio
async def test_collect_all_remote_jobs_strict_filtering_and_zero_openweb_calls():
    seen_hosts = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_hosts.append(str(request.url.host))
        url = str(request.url)
        if "himalayas.app" in url:
            if request.url.params.get("offset") != "0":
                return httpx.Response(200, json={"jobs": []})
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "title": "Senior Python Engineer",
                            "companyName": "RemoteCo",
                            "locationRestrictions": ["Worldwide"],
                            "excerpt": "100% remote FastAPI",
                            "description": "Work remotely from anywhere",
                            "pubDate": 1764585000,
                            "applicationLink": "https://himalayas.app/jobs/1",
                        },
                        {
                            "title": "Hybrid Sales Manager",
                            "companyName": "HybridCo",
                            "locationRestrictions": ["United States"],
                            "excerpt": "Hybrid 3 days in office",
                            "description": "Hybrid work model in Chicago",
                            "pubDate": 1764585000,
                            "applicationLink": "https://himalayas.app/jobs/2",
                        },
                    ]
                },
            )
        if "jobicy.com" in url:
            if request.url.params.get("cursor"):
                return httpx.Response(200, json={"jobs": []})
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": "j1",
                            "jobTitle": "DevOps Engineer",
                            "companyName": "CloudBase",
                            "jobGeo": "Europe",
                            "jobDescription": "<p>Fully remote Kubernetes</p>",
                            "pubDate": "2026-12-20T10:00:00Z",
                            "url": "https://jobicy.com/jobs/1",
                        }
                    ],
                    "nextCursor": None,
                },
            )
        if "weworkremotely.com" in url:
            if "/remote-jobs.rss" not in url:
                return httpx.Response(200, text="<rss version='2.0'><channel></channel></rss>")
            xml = """<?xml version="1.0" encoding="UTF-8"?>
            <rss version="2.0"><channel>
              <item>
                <title>Basecamp: Product Designer</title>
                <region>Anywhere in the World</region>
                <link>https://weworkremotely.com/remote-jobs/1</link>
                <description>Remote design team</description>
                <pubDate>Tue, 22 Dec 2026 08:00:00 GMT</pubDate>
              </item>
            </channel></rss>"""
            return httpx.Response(200, text=xml)
        if "remoteok.com" in url:
            return httpx.Response(
                200,
                json=[
                    {"legal": "Notice"},
                    {
                        "position": "Staff SRE",
                        "company": "ScaleOps",
                        "location": "Remote",
                        "description": "Fully remote SRE",
                        "date": "2026-12-22T09:00:00Z",
                        "url": "https://remoteok.com/remote-jobs/1",
                    },
                ],
            )
        if "workingnomads.com" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "title": "Customer Success Lead",
                        "company_name": "NomadInc",
                        "location": "USA Only",
                        "description": "Work remotely",
                        "pub_date": "2026-12-22T09:00:00Z",
                        "url": "https://www.workingnomads.com/jobs/1",
                    }
                ],
            )
        if "remotive.com" in url:
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "title": "Data Analyst",
                            "company_name": "AnalyticsCo",
                            "candidate_required_location": "Worldwide",
                            "description": "100% remote analytics",
                            "publication_date": "2026-12-22T09:00:00Z",
                            "url": "https://remotive.com/remote-jobs/1",
                        }
                    ]
                },
            )
        if "arbeitnow.com" in url:
            if request.url.params.get("page") != "1":
                return httpx.Response(200, json={"data": []})
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "title": "Go Engineer",
                            "company_name": "EuroTech",
                            "location": "Berlin, Germany",
                            "remote": True,
                            "description": "Fully remote within EU",
                            "created_at": 1764585000,
                            "url": "https://www.arbeitnow.com/jobs/1",
                        },
                        {
                            "title": "Office Engineer",
                            "company_name": "EuroTech",
                            "location": "Berlin, Germany",
                            "remote": False,
                            "description": "On-site",
                            "created_at": 1764585000,
                            "url": "https://www.arbeitnow.com/jobs/2",
                        },
                    ]
                },
            )
        if "boards-api.greenhouse.io" in url:
            if "/gitlab/" not in url:
                return httpx.Response(200, json={"jobs": []})
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "title": "Backend Engineer",
                            "location": {"name": "Remote, EMEA"},
                            "content": "100% remote engineering",
                            "updated_at": "2026-12-22T09:00:00Z",
                            "absolute_url": "https://boards.greenhouse.io/gitlab/jobs/1",
                        },
                        {
                            "title": "Facilities Coordinator",
                            "location": {"name": "San Francisco Office"},
                            "content": "In-office reception duties",
                            "updated_at": "2026-12-22T09:00:00Z",
                            "absolute_url": "https://boards.greenhouse.io/gitlab/jobs/2",
                        },
                    ]
                },
            )
        if "api.adzuna.com" in url:
            if "/us/search/1" not in url:
                return httpx.Response(200, json={"results": []})
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "Remote Cloud Architect",
                            "company": {"display_name": "CloudUS"},
                            "location": {"display_name": "US"},
                            "description": "Fully remote architecture role",
                            "created": "2026-12-22T09:00:00Z",
                            "redirect_url": "https://www.adzuna.com/job/1",
                        },
                        {
                            "title": "Remote Sensing Field Specialist",
                            "company": {"display_name": "SensorCorp"},
                            "location": {"display_name": "Houston, TX"},
                            "description": "On-site sensor calibration in Houston",
                            "created": "2026-12-22T09:00:00Z",
                            "redirect_url": "https://www.adzuna.com/job/2",
                        },
                    ]
                },
            )
        if "jobspresso.co" in url:
            if request.url.params.get("page") != "1":
                return httpx.Response(200, json=[])
            return httpx.Response(
                200,
                headers={"X-WP-TotalPages": "1"},
                json=[
                    {
                        "title": {"rendered": "Director of Product Design"},
                        "link": "https://jobspresso.co/job/design-dir/",
                        "date_gmt": "2026-12-23T05:00:00",
                        "content": {"rendered": "<p>Fully remote design leadership</p>"},
                        "meta": {
                            "_company_name": "Rightway",
                            "_job_location": "United States",
                            "_application": "https://rightway.com/jobs/1",
                            "_remote_position": 1,
                            "_filled": 0,
                        },
                    },
                    {
                        "title": {"rendered": "Filled Remote Role"},
                        "link": "https://jobspresso.co/job/filled/",
                        "date_gmt": "2026-12-23T05:00:00",
                        "content": {"rendered": "<p>Already filled</p>"},
                        "meta": {"_company_name": "OldCo", "_job_location": "Remote", "_filled": 1},
                    },
                ],
            )
        if "jobgether.com" in url:
            if request.url.params.get("page") != "1":
                return httpx.Response(200, json={"jobs": [], "pagination": {"hasMore": False}})
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "title": "Communications Lead",
                            "company": "RAND",
                            "remote": "Full Remote",
                            "location": "North America",
                            "url": "https://jobgether.com/offer/1",
                            "postedAt": "2026-12-23T04:00:00Z",
                            "contractType": "Full-time",
                        },
                        {
                            "title": "Office Receptionist",
                            "company": "LocalCorp",
                            "remote": "On-site",
                            "location": "Madrid",
                            "url": "https://jobgether.com/offer/2",
                        },
                    ],
                    "pagination": {"page": 1, "limit": 25, "hasMore": False},
                },
            )
        if "nodesk.co" in url:
            rss = """<?xml version="1.0" encoding="utf-8"?>
            <rss version="2.0"><channel>
              <item>
                <title>Incident Response Manager (Remote) at CrowdStrike</title>
                <link>https://nodesk.co/remote-jobs/crowdstrike-1/</link>
                <description>Remote cybersecurity leadership</description>
                <pubDate>Wed, 23 Dec 2026 08:00:23 +0200</pubDate>
              </item>
            </channel></rss>"""
            return httpx.Response(200, text=rss)
        if "dailyremote.com" in url:
            if request.url.params.get("page") is not None:
                return httpx.Response(200, text="<html></html>")
            dr_html = """
            <article class="lst-card js-card" data-id="1" data-company-name="IAPWE">
              <div class="lst-card__main"><h2 class="lst-card__title"><a href="/remote-job/writer-1">Freelance Writer</a></h2>
              <span class="lst-card__posted" data-posted="1 hour ago"></span>
              <span class="lst-pill"><span>Worldwide</span></span>
              <a href="/remote-writing-jobs" class="lst-pill"><span>Writing</span></a>
              <a href="/tag" class="lst-tag">editing</a></div>
            </article>
            <article class="lst-card js-card" data-id="2" data-company-name="HybridFirm">
              <div class="lst-card__main"><h2 class="lst-card__title"><a href="/remote-job/hybrid-2">Office Manager (Hybrid)</a></h2>
              <span class="lst-card__posted" data-posted="2 hours ago"></span>
              <span class="lst-pill"><span>New York</span></span></div>
            </article>"""
            return httpx.Response(200, text=dr_html)
        return httpx.Response(404)

    mocked_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with patch("app.modules.jobs.aggregators.httpx.AsyncClient", return_value=mocked_client):
        rows = await collect_all_remote_jobs(
            query="",
            adzuna_app_id="test-app-id",
            adzuna_app_key="test-key",
        )

    assert "api.openwebninja.com" not in seen_hosts
    assert "jsearch.p.rapidapi.com" not in seen_hosts

    # Exactly 1 valid strictly-remote job from each of the 13 providers
    assert len(rows) == 13
    assert {r["source_name"] for r in rows} == {
        "Himalayas Remote",
        "Jobicy Remote",
        "We Work Remotely",
        "RemoteOK",
        "Working Nomads Remote",
        "Remotive Remote",
        "Arbeitnow Remote",
        "Greenhouse Remote ATS",
        "Adzuna Remote",
        "Jobspresso",
        "Jobgether",
        "NoDesk",
        "DailyRemote",
    }
    assert all(r["is_remote"] is True for r in rows)


@pytest.mark.asyncio
async def test_global_remote_sync_and_dropdown_search_excludes_hybrid_and_keeps_worldwide():
    from app.modules.jobs.service import _SEARCH_RESULTS_CACHE

    _SEARCH_RESULTS_CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    sample_remote = [
        {
            "company": "GitLab",
            "domain": "gitlab.com",
            "source_name": "Greenhouse Remote ATS",
            "source_type": "FEED",
            "title": "Senior Security Engineer",
            "location": "Remote - EMEA",
            "is_remote": True,
            "min_yoe": 4,
            "salary_min": None,
            "salary_max": None,
            "source_url": "https://boards.greenhouse.io/gitlab/1",
            "description": "100% remote role anywhere in EMEA",
        },
        {
            "company": "HimalayasCo",
            "domain": "",
            "source_name": "Himalayas Remote",
            "source_type": "API",
            "title": "Marketing Lead",
            "location": "Remote - United States",
            "is_remote": True,
            "min_yoe": 3,
            "salary_min": None,
            "salary_max": None,
            "source_url": "https://himalayas.app/jobs/mkt",
            "description": "Remote marketing leadership role",
        },
    ]

    async with session_maker() as db:
        user = User(email="remoteuser@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)
        db.add(
            Profile(
                user_id=user.user_id,
                target_role="Software Engineer",
                location="Hyderabad, India",
                yoe=2.0,
                skills=["Python"],
            )
        )
        await db.commit()

        await JobService.ensure_seed_jobs(db)
        with patch(
            "app.modules.jobs.service.collect_all_remote_jobs",
            new=AsyncMock(return_value=sample_remote),
        ):
            inserted = await JobService.sync_external_sources(
                db, query="", source_filter="Global Remote", scope="remote_global"
            )
            assert inserted == 2

        # Dropdown filter "Global Remote" bypasses India-only and SWE role suppression,
        # includes all strictly-remote jobs (Global Remote + strictly-remote India ATS),
        # excludes Hybrid seed listings, and returns 100% strictly-remote rows
        global_res = await JobService.search_jobs_paginated(
            db, user=user, source_filter="Global Remote", match_roles=True, auto_sync_if_low=False
        )
        assert global_res["total"] >= 2
        assert {"Greenhouse Remote ATS", "Himalayas Remote"}.issubset(
            {j["source_name"] for j in global_res["jobs"]}
        )
        assert all(j["is_remote"] is True for j in global_res["jobs"])
        assert all("hybrid" not in j["location"].lower() for j in global_res["jobs"])

        # Sub-portal dropdown selection isolates that remote portal cleanly
        him_res = await JobService.search_jobs_paginated(
            db, user=user, source_filter="Himalayas Remote", match_roles=True, auto_sync_if_low=False
        )
        assert him_res["total"] == 1
        assert him_res["jobs"][0]["title"] == "Marketing Lead"

        # Hybrid seed listings are strictly rejected when remote=True globally
        all_remote = await JobService.search_jobs_paginated(
            db, user=user, remote=True, india_only=False, match_roles=False, page_size=50, auto_sync_if_low=False
        )
        assert all("hybrid" not in j["location"].lower() for j in all_remote["jobs"])

        # Explicit remote=False ("All India Portals (Non Remote)" UI mode) excludes all remote listings
        non_remote_india = await JobService.search_jobs_paginated(
            db, user=user, remote=False, india_only=True, match_roles=False, page_size=50, auto_sync_if_low=False
        )
        assert non_remote_india["total"] > 0
        assert all(j["is_remote"] is False for j in non_remote_india["jobs"])

    await engine.dispose()
