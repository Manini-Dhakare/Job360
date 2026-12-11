"""Edge-case tests for full JD ingestion, sync deduplication, chunked embeddings, and parsing."""
import math
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.ai.embeddings import BiEncoderEmbeddingEngine
from app.core.database import Base
from app.modules.auth.models import User
from app.modules.jobs.aggregators import (
    _fetch_single_greenhouse_board,
    _fetch_single_lever_board,
    extract_required_yoe,
    fetch_india_remote_boards,
    fetch_jsearch_india,
    strip_html,
)
from app.modules.jobs.models import Job
from app.modules.jobs.service import JobService
from app.modules.matching.service import build_candidate_match_context, compute_job_scores
from app.modules.profiles.models import Education, Profile
from app.modules.resumes.models import Resume
from app.modules.resumes.service import extract_job_skills


def test_strip_html_edge_cases():
    assert strip_html(None) == ""
    assert strip_html("") == ""
    assert strip_html("   \n\t  ") == ""

    raw = (
        "<style>.hidden{display:none;}</style>"
        "<script>window.alert('x');</script>"
        "<p>Line&nbsp;1</p><ul><li>Python</li><li>Kubernetes</li></ul>"
        "Apply:\r\nhttps://example.com/jobs/" + ("longtoken" * 40)
    )
    cleaned = strip_html(raw)
    assert "display:none" not in cleaned
    assert "window.alert" not in cleaned
    assert "Line 1" in cleaned
    assert "Python\nKubernetes" in cleaned
    assert ("longtoken" * 40) in cleaned


@pytest.mark.asyncio
async def test_external_fetchers_preserve_full_1000_line_jds():
    long_lines = [f"Line {i}: Build scalable distributed services in Bengaluru." for i in range(1, 1051)]
    long_lines.append("Requirements: Master's degree in Computer Science, Rust, GraphQL, Terraform.")
    html_body = "<div>" + "".join(f"<p>{line}</p>" for line in long_lines) + "</div>"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "greenhouse.io" in url:
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "title": "Staff Backend Engineer",
                            "location": {"name": "Bengaluru, India"},
                            "content": html_body,
                            "absolute_url": "https://boards.greenhouse.io/acme/jobs/1",
                        }
                    ]
                },
            )
        if "lever.co" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "text": "Platform Engineer",
                        "categories": {"location": "Hyderabad, India"},
                        "descriptionPlain": "\n".join(long_lines),
                        "hostedUrl": "https://jobs.lever.co/acme/2",
                    }
                ],
            )
        if "remotive.com" in url:
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "title": "Remote SRE (India)",
                            "candidate_required_location": "India",
                            "company_name": "RemoteCo",
                            "description": html_body,
                            "url": "https://remotive.com/jobs/3",
                        }
                    ]
                },
            )
        if "arbeitnow.com" in url:
            return httpx.Response(200, json={"data": []})
        if "jsearch.p.rapidapi.com" in url:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "job_title": "Data Engineer",
                            "employer_name": "DataIndia",
                            "job_city": "Pune",
                            "job_country": "IN",
                            "job_description": "\n".join(long_lines),
                            "job_apply_link": "https://example.in/4",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gh = await _fetch_single_greenhouse_board(client, "acme")
        lv = await _fetch_single_lever_board(client, "acme")
        rm = await fetch_india_remote_boards(client, "SRE")
        js = await fetch_jsearch_india(client, "Data", "fake-key")

    for batch in (gh, lv, rm, js):
        assert len(batch) == 1
        desc = batch[0]["description"]
        assert len(desc) > 20000
        assert desc.count("\n") >= 1000
        assert "Line 1050:" in desc
        assert "Terraform" in desc


@pytest.mark.asyncio
async def test_sync_external_sources_handles_batch_duplicates_and_upgrades_truncated_jd():
    long_tail = "\n".join(f"Requirement {i}: production reliability." for i in range(1, 200))
    batch_items = [
        {
            "company": "Acme India",
            "domain": "acme.in",
            "source_name": "Greenhouse ATS",
            "source_type": "FEED",
            "title": "Senior Python Engineer",
            "location": "Bengaluru, India",
            "is_remote": False,
            "source_url": "https://acme.in/jobs/1",
            "description": "Short JD",
        },
        # Exact duplicate within same sync batch must not trigger IntegrityError
        {
            "company": "Acme India",
            "domain": "acme.in",
            "source_name": "Lever ATS",
            "source_type": "FEED",
            "title": "Senior Python Engineer",
            "location": "Bengaluru, India",
            "is_remote": False,
            "source_url": "https://acme.in/jobs/1-dup",
            "description": "Short JD duplicate",
        },
        # Empty-title item must be skipped cleanly
        {
            "company": "Acme India",
            "source_name": "Greenhouse ATS",
            "title": "   ",
            "location": "Bengaluru, India",
            "description": "Invalid row",
        },
        # Oversized metadata fields must truncate safely without DB failure
        {
            "company": "LongCompanyIndia " * 25,
            "domain": "long.in",
            "source_name": "SourceName " * 15,
            "source_type": "API",
            "title": "Backend Developer",
            "location": "Pune, India",
            "source_url": "https://example.in/" + ("path/" * 250),
            "description": "<style>x{}</style>",
        },
    ]

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        with patch(
            "app.modules.jobs.service.collect_all_india_jobs",
            new=AsyncMock(return_value=batch_items),
        ):
            inserted = await JobService.sync_external_sources(db, query="Python")
            assert inserted == 2

        upgraded_items = [
            {
                **batch_items[0],
                "description": f"Full JD header\n{long_tail}\nKubernetes and FastAPI at the end.",
            }
        ]
        with patch(
            "app.modules.jobs.service.collect_all_india_jobs",
            new=AsyncMock(return_value=upgraded_items),
        ):
            inserted_again = await JobService.sync_external_sources(db, query="Python")
            assert inserted_again == 0

        user = User(email="edge@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        jobs = await JobService.search_jobs(db, user=user, query="Senior Python", match_roles=False)
        assert len(jobs) == 1
        assert "Kubernetes and FastAPI at the end." in jobs[0]["description"]
        assert "Kubernetes" in jobs[0]["matched_skills"] or "Kubernetes" in jobs[0]["missing_skills"]

    await engine.dispose()


def test_full_1050_line_and_unbroken_string_parsing_and_chunked_embeddings():
    lines = [f"Responsibility {i}: Collaborate with engineering teams." for i in range(1, 1051)]
    unbroken_token = "https://careers.example.com/" + ("x" * 2000)
    lines.append(unbroken_token)
    lines.append("Required qualifications: PhD in Computer Science, Kubernetes, Terraform, PyTorch.")
    full_jd = "\n".join(lines)

    skills = extract_job_skills("Staff ML Platform Engineer", full_jd)
    assert "Kubernetes" in skills
    assert "Terraform" in skills
    assert "PyTorch" in skills

    profile = Profile(
        target_role="Staff ML Platform Engineer",
        location="Bengaluru, India",
        yoe=6,
        skills=["Python", "Kubernetes", "Terraform", "PyTorch"],
    )
    educations = [Education(degree="PhD", field_of_study="Computer Science", institution="IISc")]
    resume = Resume(
        raw_text="Senior Engineer with 6 years experience in Python, Kubernetes, Terraform, PyTorch. PhD CS.",
        parsed_json={"ats": {"ats_score": 88.0}},
    )
    ctx = build_candidate_match_context(profile, resume, educations=educations)
    scores = compute_job_scores(
        job_title="Staff ML Platform Engineer",
        job_description=full_jd,
        job_location="Bengaluru, India",
        job_is_remote=False,
        job_min_yoe=4,
        profile=profile,
        resume=resume,
        use_neural=False,
        candidate_context=ctx,
    )
    assert scores["breakdown"]["education_score"] == 100.0
    assert scores["job_match_score"] >= 85.0
    assert scores["best_match_score"] > 60.0
    assert "Kubernetes" in scores["matched_skills"]
    assert "Terraform" in scores["matched_skills"]
    assert "PyTorch" in scores["matched_skills"]

    class _FakeModel:
        def __init__(self):
            self.seen_chunks = []

        def encode(self, texts, normalize_embeddings=True):
            self.seen_chunks.extend(texts)
            vecs = []
            for t in texts:
                if "TAIL_SIGNAL" in t:
                    vecs.append([0.0, 1.0])
                else:
                    vecs.append([1.0, 0.0])
            return vecs

    fake = _FakeModel()
    engine = BiEncoderEmbeddingEngine()
    engine._model = fake
    engine._torch_available = True

    prefix = "A" * 1600
    assert engine._get_cached_or_encode("   ") is None
    vec = engine._get_cached_or_encode(f"{prefix} TAIL_SIGNAL")
    assert len(fake.seen_chunks) == 2
    assert vec is not None
    assert abs(vec[0] - math.sqrt(0.5)) < 1e-6
    assert abs(vec[1] - math.sqrt(0.5)) < 1e-6


def test_extract_required_yoe_ranges_contracts_bonds_and_edge_cases():
    # Explicit ranges, minimums, word numbers, and months
    assert extract_required_yoe("Backend Engineer", "3-5 years of backend experience") == 3
    assert extract_required_yoe("Backend Engineer", "Minimum 4 yrs of distributed systems experience") == 4
    assert extract_required_yoe("Backend Engineer", "At least three years of Python experience") == 3
    assert extract_required_yoe("Backend Engineer", "Experience: 6+ yrs in SaaS") == 6
    assert extract_required_yoe("Backend Engineer", "18 months of hands-on Python experience") == 1
    assert extract_required_yoe("Intern", "6 months internship in Frontend") == 0

    # Contract & bond duration must NOT override or fabricate YOE, while contract roles WITH YOE still parse
    assert extract_required_yoe("Backend Engineer", "1-year contract position in Bengaluru.") == 0
    assert extract_required_yoe("Graduate Engineer", "2 year service bond required.") == 0
    assert extract_required_yoe(
        "Contract Backend Engineer",
        "Type: Contract (6 months). Requires 4+ years of Java & Spring Boot experience.",
    ) == 4
    assert extract_required_yoe(
        "Cloud Engineer",
        "1-year contract role requiring 5+ years of Kubernetes experience.",
    ) == 5
    assert extract_required_yoe(
        "Contract Senior Backend Engineer",
        "Contract of 2 years with renewal option.",
    ) == 4
    assert extract_required_yoe(
        "Associate Engineer",
        "Bond of 2 years mandatory. Must have 3-5 years of Python experience.",
    ) == 3

    # Degrees & company age false positives excluded
    assert extract_required_yoe("Engineer", "4-year Bachelor's degree in Computer Science.") == 0
    assert extract_required_yoe(
        "Backend Engineer",
        "Requires a 4-year B.Tech degree and 2+ years of Python experience.",
    ) == 2
    assert extract_required_yoe(
        "Cloud Engineer",
        "Founded 25 years ago, serving customers for 15 years. Looking for 3-5 yrs experience.",
    ) == 3
    assert extract_required_yoe("Product Engineer", "Established 30 years ago.") == 0

    # Role-level vs sub-tool priority & mandatory vs preferred priority
    assert extract_required_yoe(
        "Backend Engineer",
        "5+ years of software engineering experience, including 2+ years with AWS.",
    ) == 5
    assert extract_required_yoe(
        "Junior Developer",
        "0-1 years (Freshers welcome); 2+ years in React preferred.",
    ) == 0

    # Freshers & title-only fallbacks
    assert extract_required_yoe("Software Engineer", "Freshers welcome. No prior experience required.") == 0
    assert extract_required_yoe("Software Engineer Intern", "Work on APIs.") == 0
    assert extract_required_yoe("Staff / Principal Architect", "Own cloud reliability.") == 7
    assert extract_required_yoe("Senior DevOps Engineer", "Manage Kubernetes clusters.") == 4
    assert extract_required_yoe("SDE-2", "Build scalable services.") == 2
    assert extract_required_yoe("Software Engineer", "Build reliable systems.") == 0

    # Structured JSearch months override ambiguous text
    assert extract_required_yoe("Software Engineer", "Build systems.", explicit_months=60) == 5
    assert extract_required_yoe("Software Engineer", "Requires 4+ yrs", explicit_months=None) == 4


@pytest.mark.asyncio
async def test_synced_jobs_extract_and_upgrade_min_yoe_and_score_fairly():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    def handler(request: httpx.Request) -> httpx.Response:
        if "jsearch.p.rapidapi.com" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "employer_name": "FreshCo",
                            "job_publisher": "Naukri",
                            "job_title": "Software Engineer Intern",
                            "job_city": "Bengaluru",
                            "job_country": "IN",
                            "job_required_experience": {"required_experience_in_months": 0},
                            "job_description": "Freshers & new grads welcome. Build Python APIs.",
                            "job_apply_link": "https://example.in/intern",
                        },
                        {
                            "employer_name": "StaffCo",
                            "job_publisher": "LinkedIn India",
                            "job_title": "Staff Backend Engineer (Contract)",
                            "job_city": "Hyderabad",
                            "job_country": "IN",
                            "job_required_experience": {"required_experience_in_months": None},
                            "job_description": "1-year contract requiring 8+ years of Go and Kubernetes.",
                            "job_apply_link": "https://example.in/staff",
                        },
                    ]
                },
            )
        return httpx.Response(200, json={"jobs": [], "data": [], "results": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        fetched = await fetch_jsearch_india(client, "Engineer", "fake-key")
    assert len(fetched) == 2
    assert fetched[0]["min_yoe"] == 0
    assert fetched[1]["min_yoe"] == 8

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        # Simulate pre-existing stale job that wrongly had hardcoded min_yoe=2
        stale_hash = "9" * 32
        db.add(
            Job(
                title="Staff Backend Engineer (Contract)",
                company_name="StaffCo",
                description="1-year contract",
                location="Hyderabad, India",
                min_yoe=2,
                source_url="https://example.in/staff",
                source_platform="LinkedIn India",
                deduplication_hash=stale_hash,
                status="ACTIVE",
            )
        )
        await db.commit()

        from app.modules.jobs.service import make_dedup_hash

        # Adjust hash to match sync_external_sources key so re-sync exercises upgrade path
        row = (await db.execute(select(Job).where(Job.deduplication_hash == stale_hash))).scalar_one()
        row.deduplication_hash = make_dedup_hash("StaffCo", "Staff Backend Engineer (Contract)", "Hyderabad, India")
        await db.commit()

        normalized = [
            {**fetched[0], "location": "Bengaluru, India"},
            {**fetched[1], "location": "Hyderabad, India"},
        ]
        with patch("app.modules.jobs.service.collect_all_india_jobs", new=AsyncMock(return_value=normalized)):
            inserted = await JobService.sync_external_sources(db, query="Engineer")
            assert inserted == 1

        all_jobs = {j.company_name: j for j in (await db.execute(select(Job))).scalars().all()}
        assert all_jobs["FreshCo"].min_yoe == 0
        assert all_jobs["StaffCo"].min_yoe == 8
        assert "Kubernetes" in all_jobs["StaffCo"].description

        # Scoring fairness check:
        fresher_profile = Profile(target_role="Software Engineer", location="Bengaluru, India", yoe=0, skills=["Python"])
        fresher_res = Resume(raw_text="Python FastAPI fresher", parsed_json={"ats": {"ats_score": 70.0}})
        fresher_ctx = build_candidate_match_context(fresher_profile, fresher_res)
        intern_score = compute_job_scores(
            all_jobs["FreshCo"].title,
            all_jobs["FreshCo"].description,
            all_jobs["FreshCo"].location,
            False,
            all_jobs["FreshCo"].min_yoe,
            fresher_profile,
            fresher_res,
            use_neural=False,
            candidate_context=fresher_ctx,
        )
        assert intern_score["breakdown"]["experience_score"] == 100.0

        junior_profile = Profile(target_role="Backend Engineer", location="Hyderabad, India", yoe=2, skills=["Go", "Kubernetes"])
        junior_res = Resume(raw_text="2 years experience with Go and Kubernetes", parsed_json={"ats": {"ats_score": 75.0}})
        junior_ctx = build_candidate_match_context(junior_profile, junior_res)
        staff_score = compute_job_scores(
            all_jobs["StaffCo"].title,
            all_jobs["StaffCo"].description,
            all_jobs["StaffCo"].location,
            False,
            all_jobs["StaffCo"].min_yoe,
            junior_profile,
            junior_res,
            use_neural=False,
            candidate_context=junior_ctx,
        )
        assert staff_score["breakdown"]["experience_score"] == 35.0

    await engine.dispose()


@pytest.mark.asyncio
async def test_explore_pagination_cache_invalidation_sql_filter_and_parity():
    from datetime import datetime, timedelta
    from app.modules.jobs.service import _SEARCH_RESULTS_CACHE

    _SEARCH_RESULTS_CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="pager@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        profile = Profile(
            user_id=user.user_id,
            target_role="Backend Engineer",
            location="Bengaluru, India",
            yoe=3,
            skills=["Python"],
        )
        db.add(profile)
        await db.commit()
        await db.refresh(profile)

        edu = Education(profile_id=profile.profile_id, institution="IIT", degree="B.Tech", field_of_study="CS")
        db.add(edu)
        resume = Resume(
            profile_id=profile.profile_id,
            title="Main Resume",
            file_url="/tmp/main.pdf",
            raw_text="Backend Engineer Python FastAPI Bengaluru 2021-2024 B.Tech CS",
            parsed_json={"ats": {"ats_score": 84.0}},
            is_primary=True,
        )
        db.add(resume)

        now = datetime.utcnow()
        for idx in range(25):
            extra = " Kubernetes Terraform" if idx % 3 == 0 else ""
            db.add(
                Job(
                    title=f"Backend Engineer Role {idx}",
                    company_name=f"ScaleCorp {idx}",
                    description=f"<p>Build Python FastAPI services in Bengaluru.{extra}</p>",
                    location="Bengaluru, India",
                    is_remote=(idx % 2 == 0),
                    min_yoe=(idx % 5),
                    source_url=f"https://example.in/job/{idx}",
                    source_platform="Greenhouse ATS" if idx % 2 == 0 else "Naukri",
                    deduplication_hash=f"{idx + 100:032x}",
                    status="ACTIVE",
                    posted_at=now - timedelta(minutes=idx),
                    synced_at=now,
                )
            )
        await db.commit()

        # 1. Cold vs cached pagination parity (best_match, ats_score, recent, recent + min_score)
        p1 = await JobService.search_jobs_paginated(
            db, user, page=1, page_size=7, sort_by="best_match", match_roles=False, auto_sync_if_low=False
        )
        p2 = await JobService.search_jobs_paginated(
            db, user, page=2, page_size=7, sort_by="best_match", match_roles=False, auto_sync_if_low=False
        )
        assert p1["total"] == p2["total"]
        assert len(p1["jobs"]) == 7 and len(p2["jobs"]) == 7
        assert set(j["job_id"] for j in p1["jobs"]).isdisjoint({j["job_id"] for j in p2["jobs"]})
        # HTML must still be stripped lazily on both page 1 and cached page 2
        assert "<p>" not in p1["jobs"][0]["description"]
        assert "<p>" not in p2["jobs"][0]["description"]

        # Out-of-range page clamping & zero-result filter
        p_last = await JobService.search_jobs_paginated(
            db, user, page=999, page_size=7, sort_by="best_match", match_roles=False, auto_sync_if_low=False
        )
        assert p_last["page"] == p_last["total_pages"]
        p_empty = await JobService.search_jobs_paginated(
            db, user, query="NonExistentXYZToken", page=1, page_size=7, match_roles=False, auto_sync_if_low=False
        )
        assert p_empty["total"] == 0 and p_empty["total_pages"] == 1 and p_empty["jobs"] == []

        # Recent sort lazy scoring & parity with recent + min_score filter
        r1 = await JobService.search_jobs_paginated(
            db, user, page=1, page_size=5, sort_by="recent", match_roles=False, auto_sync_if_low=False
        )
        r2 = await JobService.search_jobs_paginated(
            db, user, page=2, page_size=5, sort_by="recent", match_roles=False, auto_sync_if_low=False
        )
        assert r1["jobs"][0]["posted_at"] >= r2["jobs"][0]["posted_at"]
        r_filtered = await JobService.search_jobs_paginated(
            db, user, page=1, page_size=10, sort_by="recent", min_score=70.0, match_roles=False, auto_sync_if_low=False
        )
        assert all(j["best_match_score"] >= 70.0 for j in r_filtered["jobs"])

        # SQL pushdown query + source_filter
        q_k8s = await JobService.search_jobs_paginated(
            db, user, query="Kubernetes", source_filter="Greenhouse", page=1, page_size=20, match_roles=False, auto_sync_if_low=False
        )
        assert q_k8s["total"] > 0
        assert all("Kubernetes" in j["description"] and "Greenhouse" in j["source_name"] for j in q_k8s["jobs"])

        # 2. Dynamic is_saved update without stale bookmark state
        target_id = p1["jobs"][0]["job_id"]
        assert p1["jobs"][0]["is_saved"] is False
        await JobService.save_job(db, user, target_id)
        p1_after_save = await JobService.search_jobs_paginated(
            db, user, page=1, page_size=7, sort_by="best_match", match_roles=False, auto_sync_if_low=False
        )
        assert p1_after_save["jobs"][0]["is_saved"] is True

        # 3. Candidate profile change invalidates score cache immediately
        before_k8s_score = next(j["best_match_score"] for j in q_k8s["jobs"])
        profile.skills = ["Python", "Kubernetes", "Terraform"]
        await db.commit()
        q_k8s_after_skill = await JobService.search_jobs_paginated(
            db, user, query="Kubernetes", source_filter="Greenhouse", page=1, page_size=20, match_roles=False, auto_sync_if_low=False
        )
        after_k8s_score = next(j["best_match_score"] for j in q_k8s_after_skill["jobs"])
        assert after_k8s_score > before_k8s_score

        # 4. New job insert/sync invalidates catalog fingerprint immediately
        db.add(
            Job(
                title="Unique Rust Blockchain Role",
                company_name="ChainCo",
                description="Rust Kubernetes in Bengaluru, India",
                location="Bengaluru, India",
                min_yoe=1,
                source_url="https://example.in/rust",
                source_platform="Greenhouse ATS",
                deduplication_hash="f" * 32,
                status="ACTIVE",
                posted_at=now + timedelta(minutes=1),
                synced_at=now + timedelta(minutes=1),
            )
        )
        await db.commit()
        after_new_job = await JobService.search_jobs_paginated(
            db, user, query="Unique Rust Blockchain", page=1, page_size=10, match_roles=False, auto_sync_if_low=False
        )
        assert after_new_job["total"] == 1

    await engine.dispose()


@pytest.mark.asyncio
async def test_explore_ats_sort_ranks_by_job_specific_resume_match_score():
    from datetime import datetime, timedelta
    from app.modules.jobs.service import _SEARCH_RESULTS_CACHE

    _SEARCH_RESULTS_CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="atssort@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        profile = Profile(
            user_id=user.user_id,
            target_role="Backend Engineer",
            location="Bengaluru, India",
            yoe=2,
            skills=["Python", "FastAPI", "Redis"],
        )
        db.add(profile)
        await db.commit()
        await db.refresh(profile)

        resume = Resume(
            profile_id=profile.profile_id,
            title="Python CV",
            file_url="/tmp/python.pdf",
            raw_text="Senior Python Engineer building FastAPI Redis PostgreSQL microservices in India",
            parsed_json={"skills": ["Python", "FastAPI", "Redis", "PostgreSQL"], "ats": {"ats_score": 78.0}},
            is_primary=True,
        )
        db.add(resume)

        now = datetime.utcnow()
        # Most recent posted job has LOWEST resume alignment (Ruby/Rails)
        db.add(
            Job(
                title="Ruby Engineer",
                company_name="LowMatchCo",
                description="Ruby on Rails GraphQL Sidekiq in Mumbai, India",
                location="Mumbai, India",
                min_yoe=2,
                source_url="https://example.in/ruby",
                source_platform="Naukri",
                deduplication_hash="1" * 32,
                status="ACTIVE",
                posted_at=now,
                synced_at=now,
            )
        )
        # Middle posted job has medium resume alignment
        db.add(
            Job(
                title="Platform Engineer",
                company_name="MedMatchCo",
                description="Python PostgreSQL Kubernetes Terraform in Pune, India",
                location="Pune, India",
                min_yoe=2,
                source_url="https://example.in/med",
                source_platform="Naukri",
                deduplication_hash="2" * 32,
                status="ACTIVE",
                posted_at=now - timedelta(hours=1),
                synced_at=now,
            )
        )
        # Oldest posted job has HIGHEST resume alignment (Python FastAPI Redis PostgreSQL)
        db.add(
            Job(
                title="Python FastAPI Engineer",
                company_name="HighMatchCo",
                description="Senior Python Engineer building FastAPI Redis PostgreSQL microservices in Bengaluru, India",
                location="Bengaluru, India",
                min_yoe=5,
                source_url="https://example.in/high",
                source_platform="Naukri",
                deduplication_hash="3" * 32,
                status="ACTIVE",
                posted_at=now - timedelta(hours=2),
                synced_at=now,
            )
        )
        await db.commit()

        # Filter to our 3 specific jobs via company_name or query? Use query=None and verify those 3 relative ordering!
        ats_sorted = await JobService.search_jobs_paginated(
            db, user, page=1, page_size=50, sort_by="ats_score", match_roles=False, auto_sync_if_low=False
        )
        subset = [j for j in ats_sorted["jobs"] if j["company_name"] in {"HighMatchCo", "MedMatchCo", "LowMatchCo"}]
        assert [j["company_name"] for j in subset] == ["HighMatchCo", "MedMatchCo", "LowMatchCo"]
        # ats_score itself now varies per JD based on resume quality + JD alignment
        assert subset[0]["ats_score"] > subset[1]["ats_score"] > subset[2]["ats_score"]
        assert len({j["ats_score"] for j in subset}) == 3
        assert subset[0]["resume_match_score"] > subset[1]["resume_match_score"] > subset[2]["resume_match_score"]

        # Aliases ("resume_match", "cv_alignment") produce identical ordering
        alias_sorted = await JobService.search_jobs_paginated(
            db, user, page=1, page_size=50, sort_by="cv_alignment", match_roles=False, auto_sync_if_low=False
        )
        assert [j["job_id"] for j in alias_sorted["jobs"]] == [j["job_id"] for j in ats_sorted["jobs"]]

    await engine.dispose()


@pytest.mark.asyncio
async def test_job_match_read_through_cache_invalidation_and_recommended_jobs():
    from datetime import datetime, timedelta
    from app.modules.matching.models import JobMatch
    from app.modules.matching.router import calculate_match_scores, get_job_match_breakdown, MatchCalculateRequest
    from app.modules.matching.service import MatchingService

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="matchcache@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        profile = Profile(
            user_id=user.user_id,
            target_role="Backend Engineer",
            location="Bengaluru, India",
            yoe=3,
            skills=["Python", "FastAPI"],
            updated_at=datetime.utcnow() - timedelta(minutes=10),
        )
        db.add(profile)
        await db.commit()
        await db.refresh(profile)

        resume = Resume(
            profile_id=profile.profile_id,
            title="CV.pdf",
            file_url="/tmp/cv.pdf",
            raw_text="Python FastAPI PostgreSQL Bengaluru Engineer",
            parsed_json={"skills": ["Python", "FastAPI", "PostgreSQL"], "ats": {"ats_score": 81.0}},
            is_primary=True,
            created_at=datetime.utcnow() - timedelta(minutes=10),
        )
        db.add(resume)

        now = datetime.utcnow()
        # Add 115 lower-match / older jobs so total exceeds the old .limit(100) cap
        for i in range(115):
            db.add(
                Job(
                    title=f"Legacy Ruby Role {i}",
                    company_name=f"RubyCo {i}",
                    description="Ruby Rails Sidekiq in Pune, India",
                    location="Pune, India",
                    min_yoe=4,
                    source_url=f"https://example.in/r/{i}",
                    source_platform="Naukri",
                    deduplication_hash=f"{i + 500:032x}",
                    status="ACTIVE",
                    posted_at=now - timedelta(hours=24, minutes=i),
                    synced_at=now - timedelta(hours=24),
                )
            )
        # Add a non-India newest job that must be excluded from India recommendations
        db.add(
            Job(
                title="Python FastAPI Engineer",
                company_name="USOnlyCo",
                description="Python FastAPI PostgreSQL in San Francisco, USA",
                location="San Francisco, USA",
                min_yoe=2,
                source_url="https://example.com/us",
                source_platform="Naukri",
                deduplication_hash="e" * 32,
                status="ACTIVE",
                posted_at=now + timedelta(minutes=5),
                synced_at=now,
            )
        )
        # Add the top recent India match past the first 115 rows
        top_job = Job(
            title="Senior Python FastAPI Engineer",
            company_name="IndiaTopCo",
            description="Python FastAPI PostgreSQL in Bengaluru, India",
            location="Bengaluru, India",
            min_yoe=2,
            source_url="https://example.in/top",
            source_platform="Greenhouse ATS",
            deduplication_hash="d" * 32,
            status="ACTIVE",
            posted_at=now,
            synced_at=now - timedelta(minutes=10),
        )
        db.add(top_job)
        await db.commit()
        await db.refresh(top_job)

        # 1. Explicit calculate stores JobMatch and sets from_cache=False
        calc = await calculate_match_scores(
            MatchCalculateRequest(job_id=str(top_job.job_id)),
            current_user=user,
            db=db,
        )
        assert calc["data"]["from_cache"] is False
        assert 60.0 <= calc["data"]["ats_score"] <= 99.0

        # Modify stored JobMatch value directly to prove GET reads saved JobMatch rather than recomputing
        saved_row = (
            await db.execute(select(JobMatch).where(JobMatch.user_id == user.user_id, JobMatch.job_id == top_job.job_id))
        ).scalar_one()
        saved_row.resume_match_score = 94.0
        await db.commit()

        # 2. GET /matching/job/{id} reads fresh JobMatch (from_cache=True) without calling neural scoring
        breakdown = await get_job_match_breakdown(str(top_job.job_id), current_user=user, db=db)
        assert breakdown["data"]["from_cache"] is True
        assert breakdown["data"]["resume_match_score"] == 94.0

        # 3. Updating profile invalidates stale JobMatch -> triggers recalculation
        profile.updated_at = datetime.utcnow() + timedelta(seconds=5)
        await db.commit()
        refreshed = await get_job_match_breakdown(str(top_job.job_id), current_user=user, db=db)
        assert refreshed["data"]["from_cache"] is False

        # 4. get_recommended_jobs finds IndiaTopCo past >100 rows and excludes San Francisco USOnlyCo
        recs = await MatchingService.get_recommended_jobs(db, user, limit=5)
        assert len(recs) == 5
        assert recs[0]["company_name"] == "IndiaTopCo"
        assert all(r["company_name"] != "USOnlyCo" for r in recs)

    await engine.dispose()


@pytest.mark.asyncio
async def test_job_specific_ats_score_edge_cases():
    from datetime import datetime, timedelta
    from app.modules.matching.models import JobMatch
    from app.modules.matching.router import MatchCalculateRequest, calculate_match_scores, get_job_match_breakdown

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as db:
        user = User(email="ats_edge@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        profile = Profile(
            user_id=user.user_id,
            target_role="Backend Engineer",
            location="Bengaluru, India",
            yoe=3,
            skills=["Python", "FastAPI", "Redis"],
            updated_at=datetime.utcnow() - timedelta(minutes=10),
        )
        db.add(profile)
        await db.commit()
        await db.refresh(profile)
        db.add(Education(profile_id=profile.profile_id, institution="IIT", degree="Bachelor of Technology"))

        resume_high = Resume(
            profile_id=profile.profile_id,
            title="StrongCV.pdf",
            file_url="/tmp/strong.pdf",
            raw_text="Summary Experience Skills Education. Built scalable Python FastAPI Redis microservices with PostgreSQL.",
            parsed_json={"skills": ["Python", "FastAPI", "Redis", "PostgreSQL"], "ats": {"ats_score": 85.0}},
            is_primary=True,
            created_at=datetime.utcnow() - timedelta(minutes=5),
        )
        resume_well_formatted = Resume(
            profile_id=profile.profile_id,
            title="FormattedCV.pdf",
            file_url="/tmp/fmt.pdf",
            raw_text="Python FastAPI Redis PostgreSQL",
            parsed_json={"skills": ["Python", "FastAPI", "Redis"], "ats": {"ats_score": 90.0}},
            is_primary=False,
        )
        resume_poorly_formatted = Resume(
            profile_id=profile.profile_id,
            title="PoorCV.pdf",
            file_url="/tmp/poor.pdf",
            raw_text="Python FastAPI Redis PostgreSQL",
            parsed_json={"skills": ["Python", "FastAPI", "Redis"], "ats": {"ats_score": 35.0}},
            is_primary=False,
        )
        db.add_all([resume_high, resume_well_formatted, resume_poorly_formatted])

        # (a) Same resume against matching JD vs mismatched JD
        matching_jd = "Requirements: Bachelor's degree. 2+ years experience in Python, FastAPI, Redis, PostgreSQL."
        mismatched_jd = "Requirements: 2+ years experience in Ruby on Rails, Sidekiq, GraphQL, Kubernetes."
        s_match = compute_job_scores(
            "Backend Engineer", matching_jd, "Bengaluru, India", False, 2, profile, resume_high, use_neural=False
        )
        s_mismatch = compute_job_scores(
            "Ruby Engineer", mismatched_jd, "Bengaluru, India", False, 2, profile, resume_high, use_neural=False
        )
        assert s_match["ats_score"] > s_mismatch["ats_score"] + 20.0

        # (b) Same JD scores higher for better-formatted resume (base_ats=90 vs 35) with identical text/skills
        s_fmt = compute_job_scores(
            "Backend Engineer", matching_jd, "Bengaluru, India", False, 2, profile, resume_well_formatted, use_neural=False
        )
        s_poor = compute_job_scores(
            "Backend Engineer", matching_jd, "Bengaluru, India", False, 2, profile, resume_poorly_formatted, use_neural=False
        )
        assert s_fmt["ats_score"] > s_poor["ats_score"] + 15.0

        # (c) Experience & degree criteria in JD lower ats_score
        strict_jd = "Requirements: PhD required. Minimum 8+ years experience in Python, FastAPI, Redis, PostgreSQL."
        s_strict = compute_job_scores(
            "Principal Engineer", strict_jd, "Bengaluru, India", False, 8, profile, resume_high, use_neural=False
        )
        assert s_match["ats_score"] > s_strict["ats_score"]

        # (d) Sparse / empty JD stays bounded without crashing
        s_empty = compute_job_scores(
            "Engineer", "", None, True, 0, profile, resume_high, use_neural=False
        )
        assert 0.0 <= s_empty["ats_score"] <= 99.0

        # (e) No resume -> ats_score == 0.0 cleanly & deleting resume invalidates cached JobMatch
        s_no_resume = compute_job_scores(
            "Backend Engineer", matching_jd, "Bengaluru, India", False, 2, profile, None, use_neural=False
        )
        assert s_no_resume["ats_score"] == 0.0

        job = Job(
            title="Backend Engineer",
            company_name="ATSCacheCo",
            description=matching_jd,
            location="Bengaluru, India",
            min_yoe=2,
            source_url="https://example.in/atscache",
            source_platform="Greenhouse ATS",
            deduplication_hash="f" * 32,
            status="ACTIVE",
            posted_at=datetime.utcnow(),
            synced_at=datetime.utcnow(),
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)

        calc = await calculate_match_scores(
            MatchCalculateRequest(job_id=str(job.job_id)),
            current_user=user,
            db=db,
        )
        assert calc["data"]["from_cache"] is False
        assert calc["data"]["ats_score"] > 0.0
        cached = await get_job_match_breakdown(str(job.job_id), current_user=user, db=db)
        assert cached["data"]["from_cache"] is True
        assert cached["data"]["ats_score"] > 0.0

        # Simulate deleting all resumes for the user
        await db.delete(resume_high)
        await db.delete(resume_well_formatted)
        await db.delete(resume_poorly_formatted)
        await db.commit()

        after_delete = await get_job_match_breakdown(str(job.job_id), current_user=user, db=db)
        assert after_delete["data"]["from_cache"] is False
        assert after_delete["data"]["ats_score"] == 0.0
        row = (
            await db.execute(select(JobMatch).where(JobMatch.user_id == user.user_id, JobMatch.job_id == job.job_id))
        ).scalar_one()
        assert row.ats_score == 0.0

    await engine.dispose()
