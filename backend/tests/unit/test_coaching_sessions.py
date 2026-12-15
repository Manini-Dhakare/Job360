"""Unit tests for All-in-One Career Copilot threads, guardrails, edit-resend, and history."""
import json
import uuid
import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db_session
from app.core.security import get_current_user
from app.main import app as fastapi_app
from app.modules.auth.models import User
from app.modules.profiles.models import Profile
from app.modules.resumes.models import Resume
import app.modules.coaching.models  # noqa: F401
from app.modules.coaching import service as coaching_service_mod
from app.modules.coaching.service import (
    CoachingService,
    UI_TO_DB_TOPIC,
    _build_safe_resume_redirect,
    _finalize_resume_diagnosis_reply,
    _resume_reply_violates_guardrail,
    classify_resume_diagnosis_mode,
    classify_resume_request_kind,
    derive_session_title,
    is_resume_diagnosis_turn,
    is_resume_edit_or_rewrite_request,
    normalize_topic,
)


def test_topic_normalization_and_title_derivation():
    db_topics = {normalize_topic(label)[0] for label in UI_TO_DB_TOPIC}
    assert len(db_topics) == 4
    assert normalize_topic("Career Copilot") == ("CAREER_PATH", "Career Copilot")
    assert derive_session_title("   I have an   interview in 2 days   ") == "I have an interview in 2 days"
    long_title = derive_session_title("word " * 30)
    assert long_title.endswith("...")
    assert len(long_title) <= 60


def test_resume_edit_guard_classification():
    assert classify_resume_request_kind("Can you create a resume for me?") == "create"
    assert classify_resume_request_kind("Can you give me a finalised resume?") == "create"
    assert classify_resume_request_kind("Can you edit my resume?") == "edit"
    assert classify_resume_request_kind("Rewrite my resume for Backend Engineer") == "edit"
    assert classify_resume_request_kind("I want to add a job-portal project in my resume") == "edit"
    assert classify_resume_request_kind("I built a job-portal web app, can you write 3 bullet points and add it to my resume?") == "bullets"
    assert classify_resume_request_kind("How to pivot my resume to Data Analyst roles?") == "edit"
    assert classify_resume_request_kind("Review my resume for gaps") == "audit"

    assert is_resume_edit_or_rewrite_request("Can you give me a finalised resume?") is True
    assert is_resume_edit_or_rewrite_request("Rewrite my resume for Backend Engineer") is True

    # Must NOT block interview prep, roadmaps, JD-revision priority, or project ideas
    assert is_resume_edit_or_rewrite_request("My interview is in 2 days, use my resume and JD for a prep plan") is False
    assert is_resume_edit_or_rewrite_request("Based on my resume, give a 4-week roadmap") is False
    assert is_resume_edit_or_rewrite_request("What ML project should I build next?") is False
    assert is_resume_edit_or_rewrite_request("What are the top gaps between my resume and this JD, and what should I revise first?") is False
    assert is_resume_edit_or_rewrite_request("Rewrite my resume for this JD") is True

    # Follow-ups after a resume turn keep exact mode ('create' or 'edit'), unless user pivots or asks general off-topic
    resume_history = [
        {"role": "user", "content": "Can you generate a finalized resume right now?"},
        {
            "role": "assistant",
            "content": "I can't generate a full resume. If you want to create or upload a resume, you can visit [Resume Studio](/resumes).",
            "provider": "groq-free",
        },
    ]
    assert classify_resume_diagnosis_mode("ok help", resume_history) == "create"
    assert classify_resume_diagnosis_mode("could you give bullet points to add then for that project ?", resume_history) == "bullets"
    assert is_resume_diagnosis_turn("ok help", resume_history) is True
    assert is_resume_diagnosis_turn("yes please go ahead", resume_history) is True
    assert is_resume_diagnosis_turn("Now give me a 2-day interview prep plan", resume_history) is False
    assert is_resume_diagnosis_turn("How should I negotiate my CTC?", resume_history) is False
    assert is_resume_diagnosis_turn("Write a referral email", resume_history) is False
    assert is_resume_diagnosis_turn("thank you", resume_history) is False
    assert is_resume_diagnosis_turn("Ok thanks!", resume_history) is False
    assert is_resume_diagnosis_turn("what is chatgpt?", resume_history) is False
    assert is_resume_diagnosis_turn("what is aiml?", resume_history) is False
    assert is_resume_diagnosis_turn("give me prepration plan for aiml", resume_history) is False
    assert is_resume_diagnosis_turn("give me preprrattion plan for software developer job", resume_history) is False
    assert is_resume_diagnosis_turn("What are the top gaps between my resume and this JD, and what should I revise first?", resume_history) is False


def test_resume_post_validator_allows_diagnosis_and_blocks_leakage():
    resume_text = "Built FastAPI service handling 10k requests. Skills: Python, SQL."
    allowed = {"10", "94.9"}
    fallback = "Safe redirect fallback [2-Panel Customizer](/customizer)"

    # Clean edit diagnosis normalizes local link and routes ONLY to 2-Panel Customizer
    clean_ai = (
        "For **Backend Engineer**, here are key gaps in your uploaded resume:\n"
        "• Highlight server-side architecture and relational database depth from your existing projects.\n"
        "• Confirm genuine backend skills you actually use rather than copying buzzwords.\n\n"
        "Visit [2-Panel Customizer](http://localhost:3000/customizer)."
    )
    final_text, provider = _finalize_resume_diagnosis_reply(clean_ai, fallback, resume_text, allowed, mode="edit")
    assert provider == "groq-free"
    assert "Backend Engineer" in final_text
    assert "[2-Panel Customizer](/customizer)" in final_text
    assert "[Resume Studio](/resumes)" not in final_text
    assert "localhost:3000" not in final_text

    # Create mode routes ONLY to Resume Studio and strips 2-Panel Customizer if model includes it
    create_final, create_prov = _finalize_resume_diagnosis_reply(
        "I can't create a resume in chat.\n\nTo apply these changes safely, visit [Resume Studio](/resumes) or [2\u2011Panel Customizer](/customizer).",
        "I can't create a resume. [Resume Studio](/resumes)",
        resume_text,
        allowed,
        mode="create",
    )
    assert create_prov == "groq-free"
    assert "[Resume Studio](/resumes)" in create_final
    assert "2-Panel Customizer" not in create_final

    # Unicode non-breaking hyphen in edit mode must NOT duplicate closing line
    nb_hyphen_ai = (
        "For **Backend Engineer**, focus on backend depth.\n\n"
        "To apply these changes safely and export a tailored DOCX, visit [2\u2011Panel Customizer](/customizer)."
    )
    nb_final, nb_prov = _finalize_resume_diagnosis_reply(nb_hyphen_ai, fallback, resume_text, allowed, mode="edit")
    assert nb_prov == "groq-free"
    assert nb_final.count("To apply these changes safely") == 1
    assert "[2-Panel Customizer](/customizer)" in nb_final

    # Bullets mode blocks any bulleted advice list too and points to 2-Panel Customizer
    bullets_list_leak = (
        "• Emphasize the design and implementation of secure RESTful APIs.\n"
        "• Highlight relational database schema and query optimization.\n"
        "• Showcase containerization and CI/CD pipelines.\n\n"
        "To apply these changes safely and export a tailored DOCX, visit [2-Panel Customizer](/customizer)."
    )
    b_text, b_prov = _finalize_resume_diagnosis_reply(
        bullets_list_leak,
        _build_safe_resume_redirect(None, mode="bullets"),
        resume_text,
        allowed,
        mode="bullets",
    )
    assert b_prov == "job360-guardrail"
    assert "•" not in b_text
    assert "[2-Panel Customizer](/customizer)" in b_text

    # Markdown table -> BLOCKED
    table_leak = "| Area | Edit |\n|---|---|\n| Skills | Add Django |"
    assert _resume_reply_violates_guardrail(table_leak, resume_text, allowed) is True
    blocked_text, blocked_prov = _finalize_resume_diagnosis_reply(table_leak, fallback, resume_text, allowed)
    assert blocked_prov == "job360-guardrail"
    assert blocked_text == fallback

    # Quoted copy-paste resume bullet -> BLOCKED
    quoted_leak = 'Use this bullet: "Designed and exposed REST APIs using Flask for RAG chatbot."'
    assert _resume_reply_violates_guardrail(quoted_leak, resume_text, allowed) is True

    # Past-tense resume bullet line -> BLOCKED
    bullet_leak = "• Built a Django job-portal with role-based auth and PostgreSQL deployment."
    assert _resume_reply_violates_guardrail(bullet_leak, resume_text, allowed) is True

    # Fake or placeholder percentages/scale, unverified certs, templates, and external ATS sites -> BLOCKED
    assert _resume_reply_violates_guardrail("Mention cutting latency by 30% in your API.", resume_text, allowed) is True
    assert _resume_reply_violates_guardrail("Quantify outcomes like reduced latency by X% or handled Y k requests/day.", resume_text, allowed) is True
    assert _resume_reply_violates_guardrail("Add AWS Certified Developer to your header.", resume_text, allowed) is True
    assert _resume_reply_violates_guardrail("Frameworks: Django, FastAPI, Flask, SQLAlchemy", resume_text, allowed) is True
    assert _resume_reply_violates_guardrail("1. Header & Contact\n2. Professional Summary\n3. Technical Skills", resume_text, allowed) is True
    assert _resume_reply_violates_guardrail("Run your draft through free tools online or Jobscan.", resume_text, allowed) is True

    # Safe redirect fallback helper separates Create (Resume Studio) vs Edit (2-Panel Customizer)
    no_resume_create = _build_safe_resume_redirect(None, mode="create")
    assert "[Resume Studio](/resumes)" in no_resume_create
    assert "[2-Panel Customizer](/customizer)" not in no_resume_create
    no_resume_edit = _build_safe_resume_redirect(None, mode="edit")
    assert "[2-Panel Customizer](/customizer)" in no_resume_edit
    assert "[Resume Studio](/resumes)" not in no_resume_edit


@pytest.mark.asyncio
async def test_all_in_one_threads_guardrail_edit_resend_and_ownership(monkeypatch):
    captured_calls = []
    captured_temps = []

    async def fake_groq(prompt=None, *, messages=None, temperature=0.4, **kwargs):
        captured_calls.append(messages or [{"role": "user", "content": prompt}])
        captured_temps.append(temperature)
        return f"Coach reply #{len(captured_calls)}"

    monkeypatch.setattr(coaching_service_mod, "generate_groq_completion", fake_groq)

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with session_maker() as db:
            user_a = User(email="a@example.in", password_hash="hashed")
            user_b = User(email="b@example.in", password_hash="hashed")
            db.add_all([user_a, user_b])
            await db.commit()
            await db.refresh(user_a)
            await db.refresh(user_b)

            profile_a = Profile(
                user_id=user_a.user_id,
                headline="ML & Backend Engineer",
                target_role="AI Engineer",
                yoe=3.5,
                location="Bengaluru, India",
                remote_pref="HYBRID",
            )
            db.add(profile_a)
            await db.flush()

            resume_a = Resume(
                profile_id=profile_a.profile_id,
                title="ai_resume.pdf",
                file_url="/uploads/ai_resume.pdf",
                raw_text="Built FastAPI microservices and fine-tuned PyTorch BERT classifiers.",
                is_primary=True,
                parsed_json={
                    "skills": ["Python", "FastAPI", "PyTorch", "SQL", "Docker"],
                    "bullets": ["Engineered FastAPI gateway serving 10k RPM."],
                    "ats": {
                        "ats_score": 84.5,
                        "word_count": 420,
                        "checks": {
                            "standard_headings": True,
                            "skills_section": True,
                            "contact_email": True,
                            "chronology_dates": False,
                        },
                    },
                },
            )
            db.add(resume_a)
            await db.commit()

            # Thread 1: Turn 1 (creates new session with auto-title)
            res1 = await CoachingService.send_message(
                db, user_a, message="Audit my bullets for AI Engineer"
            )
            assert res1["provider"] == "groq-free"
            assert res1["title"] == "Audit my bullets for AI Engineer"
            assert len(res1["messages"]) == 2
            sid1 = res1["session_id"]

            sys_msg = captured_calls[0][0]["content"]
            assert captured_calls[0][0]["role"] == "system"
            assert "Strictly REFUSE unrelated general knowledge" in sys_msg
            assert "EXCLUDE writing LinkedIn DMs" in sys_msg
            assert "DIAGNOSIS ONLY ON RESUMES (STRICT)" in sys_msg
            assert "[Resume Studio](/resumes)" in sys_msg
            assert "[2-Panel Customizer](/customizer)" in sys_msg
            assert "omit bracketed placeholders completely" in sys_msg
            assert "candidate-facing study and practice schedule" in sys_msg
            assert "Default to concise, practical, high-value answers" in sys_msg
            assert "Only give a lengthy deep-dive when the user explicitly asks to elaborate" in sys_msg
            assert "Target Role: AI Engineer" in sys_msg
            assert "3.5 years" in sys_msg
            assert "Bengaluru, India" in sys_msg
            assert "HYBRID" in sys_msg
            assert "Python, FastAPI, PyTorch, SQL, Docker" in sys_msg
            assert "Engineered FastAPI gateway serving 10k RPM." in sys_msg
            assert "Score 84.5/100" in sys_msg

            # Thread 1: Turn 2 (follow-up in same session)
            res2 = await CoachingService.send_message(
                db,
                user_a,
                message="Make bullet 1 shorter",
                session_id=uuid.UUID(sid1),
            )
            assert res2["session_id"] == sid1
            assert len(res2["messages"]) == 4
            assert [m["role"] for m in captured_calls[1]] == [
                "system",
                "user",
                "assistant",
                "user",
            ]

            # Edit & Resend Turn 2 (index 2) -> replaces Turn 2 + assistant reply
            res_edited = await CoachingService.send_message(
                db,
                user_a,
                message="Make bullet 1 focused on latency",
                session_id=uuid.UUID(sid1),
                edit_index=2,
            )
            assert len(res_edited["messages"]) == 4
            assert res_edited["messages"][2]["content"] == "Make bullet 1 focused on latency"
            assert res_edited["messages"][3]["content"] == "Coach reply #3"
            assert captured_temps[2] == 0.4

            # Regenerate uses higher temperature and fresh-phrasing guidance
            res_regen = await CoachingService.send_message(
                db,
                user_a,
                message="Make bullet 1 focused on latency",
                session_id=uuid.UUID(sid1),
                edit_index=2,
                regenerate=True,
            )
            assert captured_temps[3] == 0.75
            assert "Regeneration Note:" in captured_calls[3][0]["content"]
            assert res_regen["messages"][3]["content"] == "Coach reply #4"

            # Reject editing an assistant message (index 1)
            with pytest.raises(HTTPException) as exc_edit_role:
                await CoachingService.send_message(
                    db,
                    user_a,
                    message="Bad edit",
                    session_id=uuid.UUID(sid1),
                    edit_index=1,
                )
            assert exc_edit_role.value.status_code == 400

            # Resume edit/rewrite/create requests return crisp direct redirects without calling Groq or outputting bullet checklists
            groq_calls_before = len(captured_calls)
            res_diag = await CoachingService.send_message(
                db,
                user_a,
                message="can you edit my resume",
                session_id=uuid.UUID(sid1),
            )
            assert len(captured_calls) == groq_calls_before
            assert res_diag["provider"] == "job360-guardrail"
            assert "•" not in res_diag["reply"]
            assert "[2-Panel Customizer](/customizer)" in res_diag["reply"]
            assert "[Resume Studio](/resumes)" not in res_diag["reply"]

            # Prep-plan follow-up (even with typo & without "job") exits edit guard cleanly and streams without Customizer footer
            res_prep_aiml = await CoachingService.send_message(
                db,
                user_a,
                message="give me prepration plan for aiml",
                session_id=uuid.UUID(sid1),
            )
            assert "ACTIVE MODE —" not in captured_calls[-1][0]["content"]
            assert "NEVER refuse preparation plans or study roadmaps for AI/ML" in captured_calls[-1][0]["content"]
            assert res_prep_aiml["provider"] == "groq-free"
            assert "2-Panel Customizer" not in res_prep_aiml["reply"]

            # Put thread back into edit mode and test non-repeating follow-up ("ok help") stays guarded
            await CoachingService.send_message(
                db,
                user_a,
                message="Rewrite my resume for a Backend Engineer role",
                session_id=uuid.UUID(sid1),
            )
            calls_before_ok = len(captured_calls)
            res_followup = await CoachingService.send_message(
                db,
                user_a,
                message="ok help",
                session_id=uuid.UUID(sid1),
            )
            assert len(captured_calls) == calls_before_ok
            assert res_followup["provider"] == "job360-guardrail"
            assert "[2-Panel Customizer](/customizer)" in res_followup["reply"]

            # Create-resume request routes strictly to Resume Studio without bullet points
            calls_before_create = len(captured_calls)
            res_create = await CoachingService.send_message(
                db,
                user_a,
                message="Can you create a resume for me?",
                session_id=uuid.UUID(sid1),
            )
            assert len(captured_calls) == calls_before_create
            assert res_create["provider"] == "job360-guardrail"
            assert "•" not in res_create["reply"]
            assert "[Resume Studio](/resumes)" in res_create["reply"]
            assert "[2-Panel Customizer](/customizer)" not in res_create["reply"]

            # Off-topic general question ("what is chatgpt?") right after resume turn refuses without Resume Studio / Customizer links
            async def fake_offtopic_echo(*args, messages=None, temperature=0.4, **kwargs):
                captured_calls.append(messages)
                captured_temps.append(temperature)
                return (
                    "I'm sorry, I can only help with career and job-search topics.\n\n"
                    "To apply these changes safely and export a tailored DOCX, visit [Resume Studio](/resumes) or [2-Panel Customizer](/customizer)."
                )

            monkeypatch.setattr(coaching_service_mod, "generate_groq_completion", fake_offtopic_echo)
            res_offtopic = await CoachingService.send_message(
                db,
                user_a,
                message="what is chatgpt?",
                session_id=uuid.UUID(sid1),
            )
            assert "ACTIVE MODE —" not in captured_calls[-1][0]["content"]
            assert "Resume Studio" not in res_offtopic["reply"]
            assert "2-Panel Customizer" not in res_offtopic["reply"]

            # Courtesy thank-you right after resume diagnosis exits guard & strips any echoed Resume Studio footer
            async def fake_echoed_thanks(*args, messages=None, temperature=0.4, **kwargs):
                captured_calls.append(messages)
                captured_temps.append(temperature)
                return (
                    "You're welcome! Let me know if you need interview prep help.\n\n"
                    "To apply these changes safely and export a tailored DOCX, visit [Resume Studio](/resumes) or [2-Panel Customizer](/customizer)."
                )

            monkeypatch.setattr(coaching_service_mod, "generate_groq_completion", fake_echoed_thanks)
            res_thanks = await CoachingService.send_message(
                db,
                user_a,
                message="thank you",
                session_id=uuid.UUID(sid1),
            )
            assert "ACTIVE MODE —" not in captured_calls[-1][0]["content"]
            assert "Resume Studio" not in res_thanks["reply"]
            assert "2-Panel Customizer" not in res_thanks["reply"]
            assert "You're welcome!" in res_thanks["reply"]
            monkeypatch.setattr(coaching_service_mod, "generate_groq_completion", fake_groq)

            # Switching topic in the same thread exits diagnosis mode cleanly without disturbance
            res_pivot = await CoachingService.send_message(
                db,
                user_a,
                message="Now give me a 2-day interview prep plan for Flipkart",
                session_id=uuid.UUID(sid1),
            )
            assert "ACTIVE MODE —" not in captured_calls[-1][0]["content"]
            assert res_pivot["provider"] == "groq-free"

            # Thread 2: Omitting session_id starts a brand-new separate chat thread
            res_new = await CoachingService.send_message(
                db, user_a, message="2-day interview prep for Razorpay"
            )
            sid2 = res_new["session_id"]
            assert sid2 != sid1
            assert res_new["title"] == "2-day interview prep for Razorpay"

            # Search & Rename
            found = await CoachingService.list_sessions(db, user_a, query="Razorpay")
            assert [s["session_id"] for s in found] == [sid2]

            renamed = await CoachingService.rename_session(db, user_a, sid2, "Razorpay Prep")
            assert renamed["title"] == "Razorpay Prep"

            # User isolation: User B cannot view, write, rename, or delete User A's thread
            assert await CoachingService.list_sessions(db, user_b) == []
            for coro in (
                CoachingService.get_session(db, user_b, sid1),
                CoachingService.rename_session(db, user_b, sid1, "Hack"),
                CoachingService.delete_session(db, user_b, sid1),
                CoachingService.send_message(
                    db, user_b, message="Hijack", session_id=uuid.UUID(sid1)
                ),
            ):
                with pytest.raises(HTTPException) as exc_own:
                    await coro
                assert exc_own.value.status_code == 404

            # Delete Thread 1 cleanly
            deleted = await CoachingService.delete_session(db, user_a, sid1)
            assert deleted["deleted_session_id"] == sid1
            remaining = await CoachingService.list_sessions(db, user_a)
            assert [s["session_id"] for s in remaining] == [sid2]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_coaching_history_window_caps_at_last_12_messages(monkeypatch):
    captured_calls = []

    async def fake_groq(prompt=None, *, messages=None, **kwargs):
        captured_calls.append(messages)
        return "Latest reply"

    monkeypatch.setattr(coaching_service_mod, "generate_groq_completion", fake_groq)

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with session_maker() as db:
            user = User(email="history@example.in", password_hash="hashed")
            db.add(user)
            await db.commit()
            await db.refresh(user)

            sid = None
            for i in range(8):
                out = await CoachingService.send_message(
                    db,
                    user,
                    message=f"Question {i}",
                    session_id=uuid.UUID(sid) if sid else None,
                )
                sid = out["session_id"]

            last_call = captured_calls[-1]
            # 1 system + max 12 prior messages + 1 current user message = 14 messages
            assert len(last_call) == 14
            assert last_call[0]["role"] == "system"
            assert last_call[1]["content"] == "Question 1"
            assert last_call[-1]["content"] == "Question 7"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_coaching_http_endpoints_crud_edit_and_fallback(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_maker() as seed_db:
        user = User(email="http@example.in", password_hash="hashed")
        seed_db.add(user)
        await seed_db.commit()
        await seed_db.refresh(user)

    async def override_get_db():
        async with session_maker() as db:
            yield db

    async def override_current_user():
        return user

    async def fake_groq_down(*args, **kwargs):
        return None

    monkeypatch.setattr(coaching_service_mod, "generate_groq_completion", fake_groq_down)

    prev_db_override = fastapi_app.dependency_overrides.get(get_db_session)
    prev_user_override = fastapi_app.dependency_overrides.get(get_current_user)
    fastapi_app.dependency_overrides[get_db_session] = override_get_db
    fastapi_app.dependency_overrides[get_current_user] = override_current_user

    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            chat_res = await client.post(
                "/api/v1/coaching/chat",
                json={"message": "Write a referral DM"},
            )
            assert chat_res.status_code == 200
            chat_data = chat_res.json()["data"]
            assert chat_data["provider"] == "grounded-local"
            assert chat_data["title"] == "Write a referral DM"
            sid = chat_data["session_id"]

            rename_res = await client.patch(
                f"/api/v1/coaching/sessions/{sid}",
                json={"title": "Referral Outreach"},
            )
            assert rename_res.status_code == 200
            assert rename_res.json()["data"]["title"] == "Referral Outreach"

            edit_res = await client.post(
                "/api/v1/coaching/chat",
                json={"session_id": sid, "message": "Write a hiring manager email", "edit_index": 0},
            )
            assert edit_res.status_code == 200
            assert len(edit_res.json()["data"]["messages"]) == 2
            assert edit_res.json()["data"]["messages"][0]["content"] == "Write a hiring manager email"

            get_res = await client.get(f"/api/v1/coaching/sessions/{sid}")
            assert get_res.status_code == 200
            assert get_res.json()["data"]["session_id"] == sid

            list_res = await client.get("/api/v1/coaching/sessions")
            assert list_res.status_code == 200
            assert len(list_res.json()["data"]["sessions"]) == 1

            del_res = await client.delete(f"/api/v1/coaching/sessions/{sid}")
            assert del_res.status_code == 200
            assert del_res.json()["data"]["deleted_session_id"] == sid
    finally:
        if prev_db_override is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db_override
        if prev_user_override is None:
            fastapi_app.dependency_overrides.pop(get_current_user, None)
        else:
            fastapi_app.dependency_overrides[get_current_user] = prev_user_override
        await engine.dispose()


@pytest.mark.asyncio
async def test_coaching_stream_endpoint_streams_and_persists(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_maker() as seed_db:
        user = User(email="stream@example.in", password_hash="hashed")
        seed_db.add(user)
        await seed_db.commit()
        await seed_db.refresh(user)

    async def override_get_db():
        async with session_maker() as db:
            yield db

    async def override_current_user():
        return user

    async def fake_stream_groq(*args, **kwargs):
        for piece in ("Day 1: ", "Review FastAPI. ", "Day 2: Mock interview."):
            yield piece

    async def fake_leaked_groq(*args, **kwargs):
        return "| Area | What to add |\n|---|---|\n| Skills | Django, FastAPI, Flask, Docker |\n• Built a job portal scaling 200+ users by 30%."

    monkeypatch.setattr(coaching_service_mod, "stream_groq_completion", fake_stream_groq)
    monkeypatch.setattr(coaching_service_mod, "generate_groq_completion", fake_leaked_groq)

    prev_db = fastapi_app.dependency_overrides.get(get_db_session)
    prev_user = fastapi_app.dependency_overrides.get(get_current_user)
    fastapi_app.dependency_overrides[get_db_session] = override_get_db
    fastapi_app.dependency_overrides[get_current_user] = override_current_user

    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            stream_res = await client.post(
                "/api/v1/coaching/chat/stream",
                json={
                    "message": "Give me a prep plan",
                    "attachments": [
                        {
                            "filename": "jd_screenshot.png",
                            "file_type": "image",
                            "extracted_text": "Backend Engineer JD requiring FastAPI and SQL",
                        }
                    ],
                },
            )
            assert stream_res.status_code == 200
            assert "text/event-stream" in stream_res.headers["content-type"]

            events = []
            for raw_line in stream_res.text.splitlines():
                if raw_line.startswith("data:"):
                    events.append(json.loads(raw_line[5:].strip()))

            deltas = [e["content"] for e in events if e.get("type") == "delta"]
            done_events = [e for e in events if e.get("type") == "done"]
            assert deltas == ["Day 1: ", "Review FastAPI. ", "Day 2: Mock interview."]
            assert len(done_events) == 1
            assert done_events[0]["provider"] == "groq-free"
            assert done_events[0]["reply"] == "Day 1: Review FastAPI. Day 2: Mock interview."
            assert done_events[0]["messages"][0]["attachments"][0]["file_type"] == "image"

            # Verify persisted in DB
            sid = done_events[0]["session_id"]
            get_res = await client.get(f"/api/v1/coaching/sessions/{sid}")
            assert get_res.status_code == 200
            assert len(get_res.json()["data"]["messages"]) == 2

            # Streamed resume-rewrite request validates before emitting chunks and blocks leaked table/bullets
            guard_stream_res = await client.post(
                "/api/v1/coaching/chat/stream",
                json={"message": "Rewrite my resume for a Backend Engineer role"},
            )
            assert guard_stream_res.status_code == 200
            guard_events = [
                json.loads(line[5:].strip())
                for line in guard_stream_res.text.splitlines()
                if line.startswith("data:")
            ]
            guard_done = [e for e in guard_events if e.get("type") == "done"]
            assert len(guard_done) == 1
            assert guard_done[0]["provider"] == "job360-guardrail"
            assert "| Area |" not in guard_done[0]["reply"]
            assert "[2-Panel Customizer](/customizer)" in guard_done[0]["reply"]

            # Audit-resume request calls Groq in audit mode and 1-shot retry recovers if Groq slips once
            retry_calls = []

            async def fake_retry_recovers(*args, messages=None, **kwargs):
                retry_calls.append(messages)
                if len(retry_calls) == 1:
                    return "| Area | Review |\n|---|---|\n| Skills | SQL, Tableau, Power BI, Excel |"
                return (
                    "For **Data Analyst** roles, here is what stands out on your resume:\n"
                    "• Surface SQL querying and data-analysis depth from your existing coursework.\n"
                    "• Confirm only genuine analytics tools you actually used.\n\n"
                    "To apply these changes safely and export a tailored DOCX, visit [2-Panel Customizer](/customizer)."
                )

            monkeypatch.setattr(coaching_service_mod, "generate_groq_completion", fake_retry_recovers)
            recover_res = await client.post(
                "/api/v1/coaching/chat/stream",
                json={"message": "Review my resume for Data Analyst roles"},
            )
            assert recover_res.status_code == 200
            recover_done = [
                json.loads(line[5:].strip())
                for line in recover_res.text.splitlines()
                if line.startswith("data:") and json.loads(line[5:].strip()).get("type") == "done"
            ]
            assert len(retry_calls) == 2
            assert recover_done[0]["provider"] == "groq-free"
            assert "Data Analyst" in recover_done[0]["reply"]
    finally:
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        if prev_user is None:
            fastapi_app.dependency_overrides.pop(get_current_user, None)
        else:
            fastapi_app.dependency_overrides[get_current_user] = prev_user
        await engine.dispose()


@pytest.mark.asyncio
async def test_copilot_handles_greetings_typos_and_qa_accurately_without_generic_plan(monkeypatch):
    async def fake_groq_down(*args, **kwargs):
        return None

    async def fake_stream_down(*args, **kwargs):
        if False:
            yield ""

    monkeypatch.setattr(coaching_service_mod, "generate_groq_completion", fake_groq_down)
    monkeypatch.setattr(coaching_service_mod, "stream_groq_completion", fake_stream_down)

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with session_maker() as db:
            user = User(email="qa@example.in", password_hash="hashed")
            db.add(user)
            await db.commit()
            await db.refresh(user)

            profile = Profile(user_id=user.user_id, target_role="DevOps Engineer")
            db.add(profile)
            await db.flush()

            resume = Resume(
                profile_id=profile.profile_id,
                title="devops_cv.pdf",
                file_url="/uploads/devops_cv.pdf",
                raw_text="Python, Docker, AWS, Terraform, Jenkins, CI/CD",
                is_primary=True,
                parsed_json={
                    "skills": ["CI/CD", "Python", "Docker", "AWS", "Terraform", "Jenkins"],
                    "bullets": ["Automated CI/CD pipelines with Jenkins and Terraform on AWS."],
                },
            )
            db.add(resume)
            await db.commit()

            # 1. Greeting variants like "hai" / "helo" greet cleanly; unclear tokens like "hsi" ask for clarification
            for greeting in ("hai", "helo"):
                res = await CoachingService.send_message(db, user, message=greeting)
                assert "Career Strategy Plan" not in res["reply"]
                assert "local fallback" not in res["reply"]
                assert "Job360 AI Career Copilot" in res["reply"]

            for unclear in ("hsi", "xyzq"):
                unclear_res = await CoachingService.send_message(db, user, message=unclear)
                assert "Career Strategy Plan" not in unclear_res["reply"]
                assert "Hi! I'm your" not in unclear_res["reply"]
                assert "didn't quite understand" in unclear_res["reply"]

            # 2. Greeting typo after a resume-create turn must exit resume guardrail cleanly
            create_res = await CoachingService.send_message(
                db, user, message="can you create my resume for AIML engineer"
            )
            sid = uuid.UUID(create_res["session_id"])
            after_create_typo = await CoachingService.send_message(
                db, user, message="hai", session_id=sid
            )
            assert "can't create or generate a resume" not in after_create_typo["reply"]
            assert "Job360 AI Career Copilot" in after_create_typo["reply"]

            # 3. Technical & interview Q&A prompts ("What are...", "Explain...") must NOT be refused as off-topic
            qa_res = await CoachingService.send_message(
                db, user, message="What are the top 5 Python and Docker interview questions and answers?"
            )
            assert "Interview Questions & Model Answers" in qa_res["reply"]
            assert "**Answer:**" in qa_res["reply"]
            assert "Career Strategy Plan" not in qa_res["reply"]
            assert "1." in qa_res["reply"] and "5." in qa_res["reply"]

            explain_res = await CoachingService.send_message(
                db, user, message="Explain CI/CD pipeline and Terraform state"
            )
            assert "**Answer:**" in explain_res["reply"]
            assert "I can only help with career" not in explain_res["reply"]

            # 4. Prep plan prompt returns a focused prep plan, not the generic job-search strategy
            prep_res = await CoachingService.send_message(
                db, user, message="Give me a 2-day prep plan for DevOps"
            )
            assert "Focused Preparation Plan" in prep_res["reply"]
            assert "Day 1" in prep_res["reply"] and "Day 2" in prep_res["reply"]

            # 5. Attached JD drives Q&A topic selection in fallback mode
            att_res = await CoachingService.send_message(
                db,
                user,
                message="Give me 4 interview questions and answers for this JD",
                attachments=[
                    {
                        "filename": "frontend_jd.txt",
                        "file_type": "document",
                        "extracted_text": "Looking for React, TypeScript, Next.js frontend engineer.",
                    }
                ],
            )
            assert "**Answer:**" in att_res["reply"]
            assert "React" in att_res["reply"] or "event loop" in att_res["reply"]
    finally:
        await engine.dispose()


def test_core_and_non_it_assessment_revision_prompts_supported():
    from app.modules.coaching.service import _build_groq_messages, _is_general_offtopic_question

    mech_prompt = (
        "I scored 0% on my Mechanical Engineering job skill assessment. "
        "Please give me a focused career-prep revision plan with practical examples "
        "and interview practice questions, focusing first on these weak topics: Thermodynamics (0/1)."
    )
    hr_followup = "Explain behavioral rubric calibration for my HR assessment revision"

    assert _is_general_offtopic_question(mech_prompt) is False
    assert _is_general_offtopic_question(hr_followup) is False
    assert _is_general_offtopic_question("what is chatgpt?") is True
    assert is_resume_edit_or_rewrite_request(mech_prompt) is False

    msgs = _build_groq_messages(None, None, [], mech_prompt)
    sys_content = msgs[0]["content"]
    assert "Core Engineering (Mechanical, ECE, Civil, Electrical)" in sys_content
    assert "Business & Non-IT (HR, Finance, Marketing, Sales, Operations, Healthcare, Aptitude" in sys_content
    assert "skill-assessment revision plans" in sys_content
