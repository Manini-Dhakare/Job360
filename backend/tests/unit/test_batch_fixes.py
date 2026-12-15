"""Comprehensive edge-case tests for P0-2, P0-5/P3-1, P0-7/P0-8, P1-9, P2-1, P2-4, and P2-6 fixes."""
from datetime import datetime
from pathlib import Path
import uuid
import httpx
import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.ai import groq_client
from app.core import database as db_mod
from app.core.config import Settings
from app.core.database import Base, get_db_session
from app.core.security import create_access_token
from app.main import app as fastapi_app
from app.modules.auth.models import User
from app.modules.customizer import router as customizer_router
from app.modules.jobs.models import Job
from app.modules.mock_interview.schemas import CodingSubmitRequest
from app.modules.mock_interview.service import _evaluate_python_sample_cases
from app.modules.profiles import resume_autofill
from app.modules.profiles.models import Education, Profile
from app.modules.profiles.schemas import EducationPayload
from app.modules.resumes.models import Resume, ResumeAnalysis, ResumeBuild
from app.modules.resumes.service import ResumeService
from app.modules.tracker.models import Application
from app.modules.tracker.service import TrackerService


def test_python_runner_blocks_rce_dunders_builtins_and_infinite_loops():
    cases = [{"args": [[2, 7], 9], "expected": [0, 1], "label": "basic"}]

    # Valid code executes in isolated subprocess and passes
    ok = _evaluate_python_sample_cases(
        "def solve(nums, target):\n    return [0, 1]\n", "solve", cases
    )
    assert ok["syntax_ok"] is True
    assert ok["passed"] == 1

    # Dunder traversal RCE vector must be blocked
    dunder_rce = (
        "def solve(nums, target):\n"
        "    return ().__class__.__base__.__subclasses__()\n"
    )
    res_dunder = _evaluate_python_sample_cases(dunder_rce, "solve", cases)
    assert res_dunder["passed"] == 0
    assert "Restricted" in res_dunder["test_results"][0]["detail"]

    # Reflection/I/O builtins blocked
    for evil_name in ("eval('1')", "open('/etc/passwd')", "__import__('os')"):
        res_name = _evaluate_python_sample_cases(
            f"def solve(nums, target):\n    return {evil_name}\n", "solve", cases
        )
        assert res_name["passed"] == 0

    # Infinite loop terminates cleanly within timeout without hanging worker
    loop_code = "def solve(nums, target):\n    while True:\n        pass\n"
    res_loop = _evaluate_python_sample_cases(loop_code, "solve", cases)
    assert res_loop["passed"] == 0
    assert "timed out" in res_loop["test_results"][0]["detail"].lower()

    # Oversized code rejected by Pydantic schema and runner
    with pytest.raises(ValidationError):
        CodingSubmitRequest(question_id="q1", code="x = 1\n" * 5000)
    res_big = _evaluate_python_sample_cases("a" * 20001, "solve", cases)
    assert res_big["syntax_ok"] is False


def test_config_production_debug_guard_and_db_url_normalization():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DEBUG=True,
            JWT_SECRET_KEY="S" * 40,
        )

    ok = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=False,
        JWT_SECRET_KEY="S" * 40,
        DATABASE_URL="postgres://u:p@ep-cool.neon.tech/neondb?sslmode=verify-full&channel_binding=require&application_name=job360",
    )
    assert "postgresql+asyncpg://" in ok.DATABASE_URL
    assert "channel_binding" not in ok.DATABASE_URL
    assert "ssl=require" in ok.DATABASE_URL
    assert "application_name=job360" in ok.DATABASE_URL


def test_docker_and_nextjs_container_config():
    repo_root = Path(__file__).resolve().parents[3]
    next_cfg = (repo_root / "frontend" / "next.config.mjs").read_text(encoding="utf-8")
    assert 'output: "standalone"' in next_cfg

    compose_txt = (repo_root / "docker-compose.yml").read_text(encoding="utf-8")
    assert "BACKEND_URL=http://backend:8000" in compose_txt


@pytest.mark.asyncio
async def test_resume_delete_cleans_builds_and_analyses_under_fk_enforcement():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    try:
        async with session_maker() as db:
            user = User(email="fktest@example.com", password_hash="x", role="CANDIDATE", status="ACTIVE")
            db.add(user)
            await db.flush()

            prof = Profile(user_id=user.user_id, headline="Dev")
            db.add(prof)
            await db.flush()

            res = Resume(
                profile_id=prof.profile_id,
                title="Built CV",
                file_url="",
                raw_text="Python FastAPI",
                parsed_json={"skills": ["Python"], "ats": {"ats_score": 80}},
                is_primary=True,
            )
            db.add(res)
            await db.flush()

            job = Job(
                title="SWE",
                company_name="Acme",
                description="Python",
                source_url="https://example.com/j1",
                deduplication_hash=uuid.uuid4().hex,
                status="ACTIVE",
            )
            db.add(job)
            await db.flush()

            build = ResumeBuild(
                user_id=user.user_id,
                resume_id=res.resume_id,
                template_id="executive-classic",
                title="Built CV",
                input_data={},
                generated_data={},
            )
            analysis = ResumeAnalysis(
                resume_id=res.resume_id,
                job_id=job.job_id,
                score_breakdown={},
                bullet_feedback=[],
            )
            app_row = Application(
                user_id=user.user_id,
                job_id=job.job_id,
                resume_id=res.resume_id,
                status="APPLIED",
            )
            db.add_all([build, analysis, app_row])
            await db.commit()

            out = await ResumeService.delete_resume(db, user, str(res.resume_id))
            assert out["deleted_resume_id"] == str(res.resume_id)

            await db.refresh(build)
            await db.refresh(app_row)
            assert build.resume_id is None
            assert app_row.resume_id is None
            rem_analysis = (await db.execute(select(ResumeAnalysis))).scalars().all()
            assert rem_analysis == []
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_readyz_probe_and_http_client_shutdown(monkeypatch):
    async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
        ok = await client.get("/readyz")
        assert ok.status_code == 200
        assert ok.json()["status"] == "ready"

        class _BrokenEngine:
            def connect(self):
                raise RuntimeError("DB down")

        monkeypatch.setattr(db_mod, "engine", _BrokenEngine())
        fail = await client.get("/readyz")
        assert fail.status_code == 503
        assert fail.json()["status"] == "not_ready"

    http_client = groq_client._get_http_client()
    assert not http_client.is_closed
    await groq_client.close_http_client()
    assert http_client.is_closed


@pytest.mark.asyncio
async def test_customizer_added_skills_clean_and_llm_tweak_uses_settings(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_maker() as db:
            yield db

    prev_db = fastapi_app.dependency_overrides.get(get_db_session)
    fastapi_app.dependency_overrides[get_db_session] = override_get_db

    try:
        async with session_maker() as db:
            user = User(email="custclean@example.com", password_hash="x", role="CANDIDATE", status="ACTIVE")
            db.add(user)
            await db.flush()
            prof = Profile(user_id=user.user_id, headline="Backend Dev")
            db.add(prof)
            await db.flush()
            res = Resume(
                profile_id=prof.profile_id,
                title="CV",
                file_url="",
                raw_text="Summary\nBackend Engineer\n\nSkills\nPython, FastAPI\n\nExperience\n- Built REST APIs",
                parsed_json={"skills": ["Python", "FastAPI"], "bullets": ["Built REST APIs"]},
                is_primary=True,
            )
            db.add(res)
            await db.commit()
            token = create_access_token(str(user.user_id), token_version=1)

        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/resumes/customize",
                json={
                    "confirmed_skills": ["Python", "Docker", "docker", "Redis"],
                },
                headers={"Authorization": f"Bearer {token}"},
            )
            assert resp.status_code == 201 or resp.status_code == 200
            added = resp.json()["data"]["added_skills"]
            # Python (already in resume) and duplicate "docker" must not be saved
            assert added == ["Docker", "Redis"]

        # _try_llm_tweak reads settings.GROQ_API_KEY even if os.environ has none
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        monkeypatch.setattr(customizer_router.settings, "GROQ_API_KEY", "gsk_from_settings")
        monkeypatch.setattr(customizer_router.settings, "GROQ_MODEL", "llama-3.1-8b-instant")
        seen = {}

        class _Resp:
            status_code = 200
            def json(self):
                return {
                    "choices": [{
                        "message": {
                            "content": '{"tailored_summary":"Updated","customized_bullets":["B1"],"tailored_skills":["Python"],"headline":null,"assistant_note":"Done"}'
                        }
                    }]
                }

        async def fake_post(self, url, headers=None, json=None, **kwargs):
            seen["auth"] = headers.get("Authorization")
            seen["model"] = json.get("model")
            return _Resp()

        monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
        tweak_out = await customizer_router._try_llm_tweak(
            prompt="Shorten summary",
            summary="Long summary",
            skills=["Python"],
            bullets=["Built APIs"],
            job_title="Backend Engineer",
            job_skills=["Python"],
        )
        assert tweak_out is not None
        assert seen["auth"] == "Bearer gsk_from_settings"
        assert seen["model"] == "llama-3.1-8b-instant"
    finally:
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        await engine.dispose()


@pytest.mark.asyncio
async def test_tracker_interview_date_gpa_bounds_and_autofill_non_dict_guard(monkeypatch):
    # Education GPA bounds & Numeric(5, 2) precision
    assert Education.gpa.type.precision == 5
    assert EducationPayload(institution="IIT", gpa=10.0).gpa == 10.0
    assert EducationPayload(institution="CBSE", gpa=94.5).gpa == 94.5
    with pytest.raises(ValidationError):
        EducationPayload(institution="IIT", gpa=-0.5)
    with pytest.raises(ValidationError):
        EducationPayload(institution="IIT", gpa=100.5)

    # Autofill handles non-dict items inside LLM education/experience lists
    async def fake_llm(_raw):
        return {
            "is_resume": True,
            "skills": ["Python"],
            "education": ["bad-string", {"institution": "NIT", "start_date": "2020-08"}],
            "experience": [123, {"company": "Stripe", "title": "SWE", "start_date": "2024-01", "is_current": True}],
        }

    monkeypatch.setattr(resume_autofill, "_extract_with_llm", fake_llm)
    realistic_cv = (
        "Aarav Sharma | candidate@example.com | +91 9876543210 | Bengaluru, India\n"
        "Professional Summary: Backend Software Engineer with experience building scalable REST APIs.\n"
        "Education: B.Tech Computer Science, NIT Surathkal, 2020 - 2024, CGPA 9.1\n"
        "Experience: Software Engineer at Stripe (2024 - Present) working on Python, FastAPI, PostgreSQL, Docker, and Redis.\n"
        "Skills: Python, FastAPI, PostgreSQL, Docker, Redis"
    )
    extracted = await resume_autofill.extract_profile_from_resume_text(realistic_cv, ["Python", "FastAPI"])
    assert len(extracted["education"]) == 1
    assert extracted["education"][0]["institution"] == "NIT"
    assert len(extracted["experience"]) == 1
    assert extracted["experience"][0]["end_date"] is None

    # Tracker interview_date normalizes tz-aware ISO strings to naive UTC and rejects invalid dates
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    try:
        async with session_maker() as db:
            user = User(email="trackerdt@example.com", password_hash="x", role="CANDIDATE", status="ACTIVE")
            db.add(user)
            await db.flush()
            job = Job(
                title="SWE",
                company_name="Razorpay",
                description="Python",
                source_url="https://example.com/j2",
                deduplication_hash=uuid.uuid4().hex,
                status="ACTIVE",
            )
            db.add(job)
            await db.flush()
            app_row = Application(
                user_id=user.user_id,
                job_id=job.job_id,
                status="TECH_INTERVIEW",
            )
            db.add(app_row)
            await db.commit()
            await db.refresh(app_row)

            await TrackerService.update_status(
                db, user, str(app_row.app_id), interview_date="2026-12-20T10:00:00Z"
            )
            await db.refresh(app_row)
            assert app_row.interview_date == datetime(2026, 12, 20, 10, 0, 0)
            assert app_row.interview_date.tzinfo is None

            await TrackerService.update_status(
                db, user, str(app_row.app_id), interview_date="2026-12-20T15:30:00+05:30"
            )
            await db.refresh(app_row)
            assert app_row.interview_date == datetime(2026, 12, 20, 10, 0, 0)

            with pytest.raises(HTTPException) as exc:
                await TrackerService.update_status(
                    db, user, str(app_row.app_id), interview_date="not-a-valid-date"
                )
            assert exc.value.status_code == 400
    finally:
        await engine.dispose()
