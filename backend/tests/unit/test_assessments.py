"""Unit & HTTP tests for Skill Assessments Phase 1 + Phase 2 (8 tracks, AI sessions, topic breakdown, custom IT/Non-IT quizzes)."""
import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db_session
from app.core.security import get_current_user
from app.main import app as fastapi_app
from app.modules.auth.models import User
import app.modules.assessments.attempt_models  # noqa: F401
from app.modules.assessments.attempt_models import AssessmentAttempt
from app.modules.assessments.quiz_bank import (
    ALL_QUIZ_BANKS,
    QUIZ_BANK,
    resolve_quiz_by_id,
    resolve_quiz_questions,
)
from app.modules.assessments.service import AssessmentService
from app.modules.profiles.models import Profile
from app.modules.resumes.models import Resume


def _make_mock_ai_json(
    topic_prefix: str = "Async",
    count: int = 15,
    offset: int = 0,
) -> str:
    questions = []
    half = (count + 1) // 2
    for i in range(count):
        num = offset + i + 1
        topic = f"{topic_prefix} Basics" if i < half else f"{topic_prefix} Advanced"
        questions.append(
            {
                "topic": topic,
                "question": f"Scenario question {num}: how should you handle case #{num} cleanly in production?",
                "options": [
                    f"Best practice option A for {num}",
                    f"Suboptimal option B for {num}",
                    f"Incorrect option C for {num}",
                    f"Risky option D for {num}",
                ],
                "answer_index": 0 if i < half else 2,
                "explanation": f"Option {'A' if i < half else 'C'} prevents failure in scenario #{num}.",
            }
        )
    return json.dumps({"questions": questions})


def test_quiz_bank_integrity_and_sanitization():
    expected_tracks = {"python", "sql", "dsa", "aiml", "react", "qa", "devops", "java"}
    actual_tracks = {q["quiz_id"] for q in QUIZ_BANK}
    assert actual_tracks == expected_tracks

    expected_all_tracks = {
        "python", "sql", "dsa", "aiml", "react", "qa", "devops", "java",
        "mechanical", "ece", "civil", "electrical",
        "hr", "finance", "marketing", "sales", "operations", "aptitude",
    }
    assert {q["quiz_id"] for q in ALL_QUIZ_BANKS} == expected_all_tracks

    for quiz in ALL_QUIZ_BANKS:
        seen_ids = set()
        seen_prompts = set()
        for level in ("easy", "medium", "hard"):
            level_qs = resolve_quiz_questions(quiz["quiz_id"], level)
            assert len(level_qs) == 15
            for item in level_qs:
                assert item["id"] not in seen_ids
                seen_ids.add(item["id"])
                prompt_norm = " ".join(item["question"].lower().split())
                assert prompt_norm not in seen_prompts
                seen_prompts.add(prompt_norm)
                assert len(item["options"]) == 4
                assert 0 <= item["answer_index"] < 4
                assert item["explanation"].strip()
                assert "job360" not in prompt_norm
                assert "deduplication_hash" not in prompt_norm

    sanitized = AssessmentService.list_quizzes()
    assert len(sanitized) == 18
    for q in sanitized:
        assert q["stream"] in ("it", "core", "business")
        assert q["question_count"] == 15
        assert q["pass_threshold"] == 60.0
        for item in q["questions"]:
            assert "answer_index" not in item
            assert "explanation" not in item
        for level in ("easy", "medium", "hard"):
            lvl_items = q["questions_by_difficulty"][level]
            assert len(lvl_items) == 15
            for item in lvl_items:
                assert "answer_index" not in item
                assert "explanation" not in item

    assert resolve_quiz_by_id("python-backend")["quiz_id"] == "python"
    assert resolve_quiz_by_id("react-nextjs")["quiz_id"] == "react"


@pytest.mark.asyncio
async def test_assessments_phase1_and_phase2_http():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_maker() as seed_db:
        user_a = User(email="cand_a@example.in", password_hash="hashed")
        user_b = User(email="cand_b@example.in", password_hash="hashed")
        seed_db.add_all([user_a, user_b])
        await seed_db.commit()
        await seed_db.refresh(user_a)
        await seed_db.refresh(user_b)

    async def override_get_db():
        async with session_maker() as db:
            yield db

    active_user = {"current": user_a}

    async def override_current_user():
        return active_user["current"]

    prev_db = fastapi_app.dependency_overrides.get(get_db_session)
    prev_user = fastapi_app.dependency_overrides.get(get_current_user)
    fastapi_app.dependency_overrides[get_db_session] = override_get_db
    fastapi_app.dependency_overrides[get_current_user] = override_current_user

    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            # 1. List quizzes (18 tracks across IT, Core Engineering, Business & Aptitude)
            q_res = await client.get("/api/v1/assessments/quizzes")
            assert q_res.status_code == 200
            quizzes = q_res.json()["data"]
            assert len(quizzes) == 18

            # 2. Submit failing attempt (6/15 = 40% < 60%) on Python -> no badge, topic breakdown & review returned
            py_bank = resolve_quiz_by_id("python")
            assert len(py_bank["questions"]) == 15
            fail_answers = {
                q["id"]: (q["answer_index"] if idx < 6 else (q["answer_index"] + 1) % 4)
                for idx, q in enumerate(py_bank["questions"])
            }
            fail_res = await client.post(
                "/api/v1/assessments/submit",
                json={"quiz_id": "python", "answers": fail_answers},
            )
            assert fail_res.status_code == 200
            fail_data = fail_res.json()["data"]
            assert fail_data["score"] == 40.0
            assert fail_data["correct"] == 6
            assert fail_data["total"] == 15
            assert fail_data["passed"] is False
            assert fail_data["badge"] is None
            assert len(fail_data["review"]) == 15
            assert fail_data["topic_breakdown"]["topics"]
            assert fail_data["review"][5]["explanation"] == py_bank["questions"][5]["explanation"]

            # 3. Submit passing threshold (9/15 = 60%) & higher score (12/15 = 80%) -> deduplicated best badge
            pass_answers = {
                q["id"]: (q["answer_index"] if idx < 9 else (q["answer_index"] + 1) % 4)
                for idx, q in enumerate(py_bank["questions"])
            }
            pass_res = await client.post(
                "/api/v1/assessments/submit",
                json={"quiz_id": "python", "answers": pass_answers},
            )
            assert pass_res.status_code == 200
            assert pass_res.json()["data"]["score"] == 60.0
            assert pass_res.json()["data"]["badge"] == "Verified Python Badge"

            high_answers = {
                q["id"]: (q["answer_index"] if idx < 12 else (q["answer_index"] + 1) % 4)
                for idx, q in enumerate(py_bank["questions"])
            }
            high_res = await client.post(
                "/api/v1/assessments/submit",
                json={"quiz_id": "python", "answers": high_answers},
            )
            assert high_res.status_code == 200
            assert high_res.json()["data"]["score"] == 80.0
            high_id = high_res.json()["data"]["attempt_id"]

            # 4. Generate fresh AI quiz session on curated track (Hard, 20 Min timer)
            with patch(
                "app.modules.assessments.ai_generator.generate_groq_completion",
                new=AsyncMock(return_value=_make_mock_ai_json("Python", count=15)),
            ):
                gen_res = await client.post(
                    "/api/v1/assessments/generate",
                    json={
                        "quiz_id": "python",
                        "difficulty": "hard",
                        "timer_minutes": 20,
                        "prefer_fresh_ai": True,
                    },
                )
            assert gen_res.status_code == 200
            gen_data = gen_res.json()["data"]
            assert gen_data["source"] == "ai"
            assert gen_data["fallback_used"] is False
            assert gen_data["difficulty"] == "hard"
            assert gen_data["timer_minutes"] == 20
            assert gen_data["session_id"]
            assert len(gen_data["questions"]) == 15
            for q in gen_data["questions"]:
                assert "answer_index" not in q
                assert "explanation" not in q

            # User B cannot submit against User A's session_id
            active_user["current"] = user_b
            b_sub = await client.post(
                "/api/v1/assessments/submit",
                json={"quiz_id": "python", "session_id": gen_data["session_id"], "answers": {}},
            )
            assert b_sub.status_code == 404
            active_user["current"] = user_a

            # User A submits AI session: gets first 8 right ("Python Basics" 8/8) and next 7 wrong ("Python Advanced" 0/7)
            ai_answers = {q["id"]: 0 for q in gen_data["questions"]}
            ai_sub = await client.post(
                "/api/v1/assessments/submit",
                json={
                    "quiz_id": "python",
                    "session_id": gen_data["session_id"],
                    "answers": ai_answers,
                    "time_spent_seconds": 215,
                },
            )
            assert ai_sub.status_code == 200

            # Replaying the exact same consumed session_id is blocked with 409 Conflict
            ai_replay = await client.post(
                "/api/v1/assessments/submit",
                json={
                    "quiz_id": "python",
                    "session_id": gen_data["session_id"],
                    "answers": ai_answers,
                },
            )
            assert ai_replay.status_code == 409
            ai_sub_data = ai_sub.json()["data"]
            assert ai_sub_data["score"] == 53.3
            assert ai_sub_data["difficulty"] == "hard"
            assert ai_sub_data["time_spent_seconds"] == 215
            assert "Python Basics (8/8)" in ai_sub_data["topic_breakdown"]["strong_topics"]
            assert "Python Advanced (0/7)" in ai_sub_data["topic_breakdown"]["weak_topics"]

            # Saved AI attempt detail replays exact AI questions & topic breakdown
            ai_det = await client.get(f"/api/v1/assessments/attempts/{ai_sub_data['attempt_id']}")
            assert ai_det.status_code == 200
            assert len(ai_det.json()["data"]["review"]) == 15
            assert ai_det.json()["data"]["review"][0]["question"].startswith("Scenario question 1:")
            assert ai_det.json()["data"]["topic_breakdown"]["strong_topics"] == ["Python Basics (8/8)"]

            # 5. Curated track fallback when Groq returns None -> serves matching Hard curated bank (15 Qs)
            with patch(
                "app.modules.assessments.ai_generator.generate_groq_completion",
                new=AsyncMock(return_value=None),
            ):
                fb_res = await client.post(
                    "/api/v1/assessments/generate",
                    json={"quiz_id": "sql", "difficulty": "hard", "timer_minutes": 15},
                )
            assert fb_res.status_code == 200
            fb_data = fb_res.json()["data"]
            assert fb_data["source"] == "bank_fallback"
            assert fb_data["fallback_used"] is True
            assert fb_data["difficulty"] == "hard"
            assert len(fb_data["questions"]) == 15
            hard_sql_ids = {q["id"] for q in resolve_quiz_questions("sql", "hard")}
            assert {q["id"] for q in fb_data["questions"]} == hard_sql_ids

            # 5b. Direct Curated Bank Easy submission (no session_id) grades against Easy bank & replays Easy review
            easy_py = resolve_quiz_questions("python", "easy")
            assert len(easy_py) == 15
            easy_answers = {q["id"]: q["answer_index"] for q in easy_py}
            easy_sub = await client.post(
                "/api/v1/assessments/submit",
                json={"quiz_id": "python", "difficulty": "easy", "answers": easy_answers},
            )
            assert easy_sub.status_code == 200
            easy_data = easy_sub.json()["data"]
            assert easy_data["score"] == 100.0
            assert easy_data["difficulty"] == "easy"
            assert {r["id"] for r in easy_data["review"]} == {q["id"] for q in easy_py}

            easy_det = await client.get(f"/api/v1/assessments/attempts/{easy_data['attempt_id']}")
            assert easy_det.status_code == 200
            assert easy_det.json()["data"]["difficulty"] == "easy"
            assert {r["id"] for r in easy_det.json()["data"]["review"]} == {q["id"] for q in easy_py}

            # 6. Custom Non-IT Skill + JD quiz generation & badge award
            with patch(
                "app.modules.assessments.ai_generator.generate_groq_completion",
                new=AsyncMock(return_value=_make_mock_ai_json("Talent", count=15)),
            ):
                cust_res = await client.post(
                    "/api/v1/assessments/generate",
                    json={
                        "custom_skill": "HR Talent Acquisition",
                        "job_description": "Hiring specialist for structured interviews and sourcing.",
                        "difficulty": "medium",
                        "timer_minutes": 0,
                    },
                )
            assert cust_res.status_code == 200
            cust_data = cust_res.json()["data"]
            assert cust_data["quiz_id"] == "custom-hr-talent-acquisition"
            assert len(cust_data["questions"]) == 15
            cust_answers = {
                q["id"]: (0 if idx < 8 else 2)
                for idx, q in enumerate(cust_data["questions"])
            }
            cust_sub = await client.post(
                "/api/v1/assessments/submit",
                json={
                    "quiz_id": cust_data["quiz_id"],
                    "session_id": cust_data["session_id"],
                    "answers": cust_answers,
                },
            )
            assert cust_sub.status_code == 200
            assert cust_sub.json()["data"]["score"] == 100.0
            assert cust_sub.json()["data"]["badge"] == "Verified HR Talent Acquisition Badge"

            # Custom quiz returns 503 honestly when Groq is unavailable
            with patch(
                "app.modules.assessments.ai_generator.generate_groq_completion",
                new=AsyncMock(return_value=None),
            ):
                cust_fail = await client.post(
                    "/api/v1/assessments/generate",
                    json={"custom_skill": "Supply Chain"},
                )
            assert cust_fail.status_code == 503
            assert "18 curated skill tracks" in cust_fail.json()["error"]["message"]

            # 7. Legacy Phase 1 flat answers_json row compatibility check
            async with session_maker() as legacy_db:
                legacy_row = AssessmentAttempt(
                    user_id=user_a.user_id,
                    quiz_id="sql",
                    quiz_title="SQL",
                    skill="SQL",
                    score=10.0,
                    correct_count=1,
                    total_questions=10,
                    passed=False,
                    badge=None,
                    answers_json={"sql-1": 1},
                )
                legacy_db.add(legacy_row)
                await legacy_db.commit()
                await legacy_db.refresh(legacy_row)
                legacy_id = str(legacy_row.attempt_id)

            leg_det = await client.get(f"/api/v1/assessments/attempts/{legacy_id}")
            assert leg_det.status_code == 200
            assert leg_det.json()["data"]["topic_breakdown"]["topics"]
            assert len(leg_det.json()["data"]["review"]) == 10

            # 8. User isolation: user_b history is empty and cannot inspect user_a attempt
            active_user["current"] = user_b
            b_hist = await client.get("/api/v1/assessments/history")
            assert b_hist.json()["data"] == {"badges": [], "attempts": []}

            b_det = await client.get(f"/api/v1/assessments/attempts/{high_id}")
            assert b_det.status_code == 404

            # 9. Unknown quiz returns 404 on submit
            missing_res = await client.post(
                "/api/v1/assessments/submit",
                json={"quiz_id": "nonexistent", "answers": {}},
            )
            assert missing_res.status_code == 404

            # 10. Delete attempt ownership isolation, history cleanup & dynamic badge recalculation
            active_user["current"] = user_b
            b_del = await client.delete(f"/api/v1/assessments/attempts/{high_id}")
            assert b_del.status_code == 404

            active_user["current"] = user_a
            bad_del = await client.delete("/api/v1/assessments/attempts/not-a-uuid")
            assert bad_del.status_code == 400

            # Deleting failed 50% attempt preserves 100% Python badge cleanly
            del_fail = await client.delete(f"/api/v1/assessments/attempts/{fail_data['attempt_id']}")
            assert del_fail.status_code == 200
            assert del_fail.json()["data"]["deleted_attempt_id"] == fail_data["attempt_id"]
            py_badge_after_fail_del = next(
                b for b in del_fail.json()["data"]["badges"] if b["quiz_id"] == "python"
            )
            assert py_badge_after_fail_del["best_score"] == 100.0

            # Deleting 100% and 80% Python attempts recalculates badge cleanly from remaining 60% pass attempt
            del_easy = await client.delete(f"/api/v1/assessments/attempts/{easy_data['attempt_id']}")
            assert del_easy.status_code == 200
            assert next(b for b in del_easy.json()["data"]["badges"] if b["quiz_id"] == "python")["best_score"] == 80.0

            del_high = await client.delete(f"/api/v1/assessments/attempts/{high_id}")
            assert del_high.status_code == 200
            py_badge_after_high_del = next(
                b for b in del_high.json()["data"]["badges"] if b["quiz_id"] == "python"
            )
            assert py_badge_after_high_del["best_score"] == 60.0

            # Deleted attempt is gone on subsequent GET
            gone_get = await client.get(f"/api/v1/assessments/attempts/{high_id}")
            assert gone_get.status_code == 404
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
async def test_assessments_badge_date_history_pagination_and_jd_limit():
    from app.modules.assessments.ai_generator import _build_generation_prompt

    long_jd = ("Enterprise backend role. " * 120) + "REQUIRED_TAIL_SKILL_KUBERNETES"
    assert len(long_jd) > 2500
    prompt = _build_generation_prompt(skill="DevOps", difficulty="medium", job_description=long_jd)
    assert "REQUIRED_TAIL_SKILL_KUBERNETES" in prompt

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_maker() as db:
        user = User(email="hist_pag@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        now = datetime.utcnow()
        best_date = now - timedelta(days=5)
        recent_date = now - timedelta(days=1)

        # Earlier attempt has higher score (90%) -> earned_at must match best_date
        db.add(
            AssessmentAttempt(
                user_id=user.user_id,
                quiz_id="python",
                quiz_title="Python",
                skill="Python",
                score=90.0,
                correct_count=9,
                total_questions=10,
                passed=True,
                badge="Verified Python Badge",
                answers_json={},
                submitted_at=best_date,
            )
        )
        db.add(
            AssessmentAttempt(
                user_id=user.user_id,
                quiz_id="python",
                quiz_title="Python",
                skill="Python",
                score=70.0,
                correct_count=7,
                total_questions=10,
                passed=True,
                badge="Verified Python Badge",
                answers_json={},
                submitted_at=recent_date,
            )
        )
        # Seed 33 extra attempts so total > 30 tests pagination cleanly
        for i in range(33):
            db.add(
                AssessmentAttempt(
                    user_id=user.user_id,
                    quiz_id="sql",
                    quiz_title="SQL",
                    skill="SQL",
                    score=40.0,
                    correct_count=4,
                    total_questions=10,
                    passed=False,
                    badge=None,
                    answers_json={},
                    submitted_at=now - timedelta(days=10 + i),
                )
            )
        await db.commit()

        page1 = await AssessmentService.get_history(db, user, limit=15, offset=0)
        assert page1["total_attempts"] == 35
        assert page1["has_more"] is True
        assert len(page1["attempts"]) == 15
        py_badge = next(b for b in page1["badges"] if b["quiz_id"] == "python")
        assert py_badge["best_score"] == 90.0
        assert py_badge["earned_at"] == best_date.isoformat()

        page3 = await AssessmentService.get_history(db, user, limit=15, offset=30)
        assert len(page3["attempts"]) == 5
        assert page3["has_more"] is False

    await engine.dispose()


@pytest.mark.asyncio
async def test_ai_generator_auto_retry_and_truncated_json_recovery():
    from app.modules.assessments.ai_generator import generate_quiz_questions

    # Attempt 1 fails with empty/broken text, Attempt 2 returns valid 15-question JSON
    with patch(
        "app.modules.assessments.ai_generator.generate_groq_completion",
        new=AsyncMock(side_effect=["not json at all", _make_mock_ai_json("Product", count=15)]),
    ) as mock_llm:
        qs, src, used_fb = await generate_quiz_questions(skill="Product Manager", difficulty="hard")
    assert mock_llm.await_count == 2
    assert src == "ai"
    assert used_fb is False
    assert len(qs) == 15

    # Partial 10-question response triggers 1 focused top-up call to reach 15 unique questions
    with patch(
        "app.modules.assessments.ai_generator.generate_groq_completion",
        new=AsyncMock(
            side_effect=[
                _make_mock_ai_json("Partial", count=10),
                _make_mock_ai_json("PartialTopup", count=5, offset=10),
            ]
        ),
    ) as mock_topup:
        qs_topup, src_topup, _ = await generate_quiz_questions(skill="Analytics", difficulty="medium")
    assert mock_topup.await_count == 2
    assert src_topup == "ai"
    assert len(qs_topup) == 15
    assert len({q["id"] for q in qs_topup}) == 15

    # Truncated JSON tail after 6 complete items still rescues those 6 items cleanly
    full_obj = json.loads(_make_mock_ai_json("Operations", count=10))
    truncated = json.dumps({"questions": full_obj["questions"][:6]})[:-2] + ', {"topic": "CutOff'
    with patch(
        "app.modules.assessments.ai_generator.generate_groq_completion",
        new=AsyncMock(side_effect=[truncated, truncated, None]),
    ):
        qs_rescued, src_rescued, _ = await generate_quiz_questions(skill="Operations Lead")
    assert src_rescued == "ai"
    assert len(qs_rescued) == 6


def test_ai_generator_difficulty_calibration_and_hallucination_guard():
    from app.modules.assessments.ai_generator import (
        _build_generation_prompt,
        _validate_generated_questions,
    )

    hard_anchors = resolve_quiz_questions("python", "hard")[:2]
    prompt = _build_generation_prompt(
        skill="Python",
        difficulty="hard",
        level_anchors=hard_anchors,
        avoid_questions=[q["question"] for q in hard_anchors],
    )
    assert "STRICT DIFFICULTY LEVEL: HARD" in prompt
    assert "Python language internals" in prompt
    assert "TARGET DIFFICULTY CALIBRATION EXAMPLES (HARD" in prompt

    hallucinated_and_valid = {
        "questions": [
            {
                "topic": "Serialization",
                "question": "When serializing objects with pickle, which flag prevents arbitrary code execution?",
                "options": ["protocol=0", "fix_imports=True", "allow_pickle=False", "protocol=5"],
                "answer_index": 2,
                "explanation": "allow_pickle=False prevents pickle code execution.",
            },
            {
                "topic": "Ambiguous",
                "question": "Which option applies to Python iterators cleanly in production?",
                "options": ["Option 1", "Option 2", "Option 3", "All of the above"],
                "answer_index": 3,
                "explanation": "All options apply cleanly here.",
            },
            {
                "topic": "Descriptors",
                "question": "How does a data descriptor take precedence over instance __dict__ lookups in Python?",
                "options": [
                    "Objects define both __get__ and __set__ or __delete__",
                    "Objects define only __repr__",
                    "Classes inherit from tuple",
                    "Attributes live inside globals()",
                ],
                "answer_index": 0,
                "explanation": "Data descriptors implementing __set__/__delete__ override instance __dict__ entries in object.__getattribute__.",
            },
        ]
    }
    validated = _validate_generated_questions(hallucinated_and_valid, default_skill="Python", id_prefix="pyh")
    assert len(validated) == 1
    assert validated[0]["topic"] == "Descriptors"


@pytest.mark.asyncio
async def test_assessments_phase3_resume_recommendations_it_and_non_it():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_maker() as db:
        tech_user = User(email="tech_rec@example.in", password_hash="hashed")
        hr_user = User(email="hr_rec@example.in", password_hash="hashed")
        empty_user = User(email="empty_rec@example.in", password_hash="hashed")
        db.add_all([tech_user, hr_user, empty_user])
        await db.commit()
        for u in (tech_user, hr_user, empty_user):
            await db.refresh(u)

        tech_profile = Profile(user_id=tech_user.user_id, target_role="AI/ML Engineer", headline="Backend & ML")
        hr_profile = Profile(user_id=hr_user.user_id, target_role="HR Manager", headline="People Operations")
        db.add_all([tech_profile, hr_profile])
        await db.commit()
        await db.refresh(tech_profile)
        await db.refresh(hr_profile)

        db.add(
            Resume(
                profile_id=tech_profile.profile_id,
                title="ai_backend_cv.pdf",
                file_url="/uploads/ai_backend_cv.pdf",
                raw_text="Built Python FastAPI microservices, SQL queries, and JavaScript dashboards.",
                parsed_json={"skills": ["Python", "SQL", "JavaScript", "PyTorch"]},
                is_primary=True,
            )
        )
        db.add(
            Resume(
                profile_id=hr_profile.profile_id,
                title="hr_manager_resume.pdf",
                file_url="/uploads/hr_manager_resume.pdf",
                raw_text="Led full-cycle Talent Acquisition, recruiting, employee onboarding, and payroll audits.",
                parsed_json={"skills": []},
                is_primary=True,
            )
        )
        # Mark Python as already verified for tech_user
        db.add(
            AssessmentAttempt(
                user_id=tech_user.user_id,
                quiz_id="python",
                quiz_title="Python",
                skill="Python",
                score=90.0,
                correct_count=9,
                total_questions=10,
                passed=True,
                badge="Verified Python Badge",
                answers_json={},
            )
        )
        await db.commit()

    async def override_get_db():
        async with session_maker() as db:
            yield db

    active_user = {"current": empty_user}

    async def override_current_user():
        return active_user["current"]

    prev_db = fastapi_app.dependency_overrides.get(get_db_session)
    prev_user = fastapi_app.dependency_overrides.get(get_current_user)
    fastapi_app.dependency_overrides[get_db_session] = override_get_db
    fastapi_app.dependency_overrides[get_current_user] = override_current_user

    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            # 1. User without resume/goal gets clean none state
            r_empty = await client.get("/api/v1/assessments/recommendations")
            assert r_empty.status_code == 200
            d_empty = r_empty.json()["data"]
            assert d_empty["has_resume"] is False
            assert d_empty["domain_type"] == "none"
            assert d_empty["recommendations"] == []

            # 2. IT user gets Python, SQL, AI/ML; word boundary ensures JavaScript does NOT match Java
            active_user["current"] = tech_user
            r_tech = await client.get("/api/v1/assessments/recommendations")
            assert r_tech.status_code == 200
            d_tech = r_tech.json()["data"]
            assert d_tech["has_resume"] is True
            assert d_tech["domain_type"] == "tech"
            rec_ids = [item["quiz_id"] for item in d_tech["recommendations"]]
            assert "python" in rec_ids
            assert "sql" in rec_ids
            assert "aiml" in rec_ids
            assert "java" not in rec_ids
            py_rec = next(item for item in d_tech["recommendations"] if item["quiz_id"] == "python")
            assert py_rec["verified"] is True
            assert py_rec["best_score"] == 90.0

            # 3. Business / Non-IT HR user auto-opens Business stream & HR track
            active_user["current"] = hr_user
            r_hr = await client.get("/api/v1/assessments/recommendations")
            assert r_hr.status_code == 200
            d_hr = r_hr.json()["data"]
            assert d_hr["has_resume"] is True
            assert d_hr["domain_type"] == "non_tech"
            assert d_hr["default_stream"] == "business"
            assert len(d_hr["recommendations"]) >= 1
            assert d_hr["recommendations"][0]["kind"] == "track"
            assert d_hr["recommendations"][0]["quiz_id"] == "hr"

            # 4. Core Engineering user (Mechanical / ECE / Civil) auto-opens Core Engineering stream
            from app.modules.assessments.recommendations import build_resume_recommendations
            mech_rec = build_resume_recommendations(
                skills=[],
                target_role="Mechanical Design Engineer",
                headline="SolidWorks & Manufacturing",
                raw_text="Proficient in SolidWorks, AutoCAD, GD&T, and CNC machining.",
                resume_title="mech_cv.pdf",
                has_resume=True,
                earned_badges_by_quiz_id={},
            )
            assert mech_rec["domain_type"] == "core"
            assert mech_rec["default_stream"] == "core"
            assert mech_rec["recommendations"][0]["quiz_id"] == "mechanical"

            nurse_rec = build_resume_recommendations(
                skills=[],
                target_role="Clinical Staff Nurse",
                headline="Patient Care",
                raw_text="Emergency ward triage, vitals monitoring, and patient chart safety.",
                resume_title="nurse_cv.pdf",
                has_resume=True,
                earned_badges_by_quiz_id={},
            )
            assert nurse_rec["domain_type"] == "non_tech"
            assert nurse_rec["default_stream"] == "custom"
            assert nurse_rec["recommendations"][0]["kind"] == "custom"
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
async def test_assessments_badge_date_history_pagination_and_jd_limit():
    from app.modules.assessments.ai_generator import _build_generation_prompt

    long_jd = ("Enterprise backend role. " * 120) + "REQUIRED_TAIL_SKILL_KUBERNETES"
    assert len(long_jd) > 2500
    prompt = _build_generation_prompt(skill="DevOps", difficulty="medium", job_description=long_jd)
    assert "REQUIRED_TAIL_SKILL_KUBERNETES" in prompt

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_maker() as db:
        user = User(email="hist_pag@example.in", password_hash="hashed")
        db.add(user)
        await db.commit()
        await db.refresh(user)

        now = datetime.utcnow()
        best_date = now - timedelta(days=5)
        recent_date = now - timedelta(days=1)

        # Earlier attempt has higher score (90%) -> earned_at must match best_date
        db.add(
            AssessmentAttempt(
                user_id=user.user_id,
                quiz_id="python",
                quiz_title="Python",
                skill="Python",
                score=90.0,
                correct_count=9,
                total_questions=10,
                passed=True,
                badge="Verified Python Badge",
                answers_json={},
                submitted_at=best_date,
            )
        )
        db.add(
            AssessmentAttempt(
                user_id=user.user_id,
                quiz_id="python",
                quiz_title="Python",
                skill="Python",
                score=70.0,
                correct_count=7,
                total_questions=10,
                passed=True,
                badge="Verified Python Badge",
                answers_json={},
                submitted_at=recent_date,
            )
        )
        # Seed 33 extra attempts so total > 30 tests pagination cleanly
        for i in range(33):
            db.add(
                AssessmentAttempt(
                    user_id=user.user_id,
                    quiz_id="sql",
                    quiz_title="SQL",
                    skill="SQL",
                    score=40.0,
                    correct_count=4,
                    total_questions=10,
                    passed=False,
                    badge=None,
                    answers_json={},
                    submitted_at=now - timedelta(days=10 + i),
                )
            )
        await db.commit()

        page1 = await AssessmentService.get_history(db, user, limit=15, offset=0)
        assert page1["total_attempts"] == 35
        assert page1["has_more"] is True
        assert len(page1["attempts"]) == 15
        py_badge = next(b for b in page1["badges"] if b["quiz_id"] == "python")
        assert py_badge["best_score"] == 90.0
        assert py_badge["earned_at"] == best_date.isoformat()

        page3 = await AssessmentService.get_history(db, user, limit=15, offset=30)
        assert len(page3["attempts"]) == 5
        assert page3["has_more"] is False

    await engine.dispose()
