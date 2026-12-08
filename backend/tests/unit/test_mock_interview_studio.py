"""End-to-end tests for Student Mock Interview Studio endpoints and strict student isolation."""
import io
import sys
import uuid
from pathlib import Path

from docx import Document
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.database import Base  # noqa: E402
from app.modules.auth.models import User  # noqa: E402
import app.modules.mock_interview.models  # noqa: F401, E402
from app.modules.mock_interview.schemas import (  # noqa: E402
    CodingSubmitRequest,
    CreateMockSessionRequest,
    GenerateProjectQuestionsRequest,
    NextQuestionRequest,
    SubmitAnswerRequest,
    TTSRequest,
)
from app.modules.mock_interview.router import (  # noqa: E402
    _synthesize_standard_sapi_wav,
    mock_tts_helper,
)
from app.modules.mock_interview.service import (  # noqa: E402
    MockInterviewService,
    _evaluate_python_sample_cases,
)


def _run_coro(coro):
    """Step an async coroutine without spawning loopback event-loop sockets in restricted environments."""
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Coroutine yielded unexpectedly during synchronous unit test")


class _SyncAsyncSessionAdapter:
    """Wraps a real synchronous SQLAlchemy Session to satisfy AsyncSession calls in unit tests."""

    def __init__(self, sync_sess):
        self._s = sync_sess

    def add(self, obj):
        self._s.add(obj)

    def add_all(self, objs):
        self._s.add_all(objs)

    async def execute(self, stmt):
        return self._s.execute(stmt)

    async def commit(self):
        self._s.commit()

    async def refresh(self, obj):
        self._s.refresh(obj)

    async def delete(self, obj):
        self._s.delete(obj)


class _FakeUploadFile:
    def __init__(self, filename: str, raw: bytes):
        self.filename = filename
        self._raw = raw

    async def read(self) -> bytes:
        return self._raw


def test_parse_document_docx_and_txt_and_validation():
    doc = Document()
    doc.add_paragraph("SMITA BANSODE")
    doc.add_paragraph("AI/ML Engineer")
    doc.add_paragraph("PROJECTS")
    doc.add_paragraph("ANPR Number Plate Detection System")
    doc.add_paragraph("CORE SKILLS")
    doc.add_paragraph("Python, FastAPI, SQL, PyTorch, Docker")
    buf = io.BytesIO()
    doc.save(buf)

    parsed = _run_coro(MockInterviewService.parse_document(_FakeUploadFile("resume.docx", buf.getvalue())))
    assert parsed["filename"] == "resume.docx"
    assert "Python" in parsed["skills"]
    assert "SMITA BANSODE" in parsed["text"]

    parsed_jd = _run_coro(
        MockInterviewService.parse_document(_FakeUploadFile("jd.txt", b"Backend Engineer using Python, FastAPI, PostgreSQL"))
    )
    assert "FastAPI" in parsed_jd["skills"]

    try:
        _run_coro(MockInterviewService.parse_document(_FakeUploadFile("photo.png", b"12345")))
        assert False, "Should reject unsupported extension"
    except HTTPException as exc:
        assert exc.status_code == 400


def test_python_sample_runner_safety_and_correctness():
    cases = [
        {"args": [[2, 7, 11, 15], 9], "expected": [0, 1], "label": "two_sum_basic"},
        {"args": [[3, 2, 4], 6], "expected": [1, 2], "label": "two_sum_mid"},
    ]
    good_code = (
        "def two_sum_indices(nums, target):\n"
        "    seen = {}\n"
        "    for i, v in enumerate(nums):\n"
        "        if target - v in seen:\n"
        "            return [seen[target - v], i]\n"
        "        seen[v] = i\n"
    )
    res_ok = _evaluate_python_sample_cases(good_code, "two_sum_indices", cases)
    assert res_ok["syntax_ok"] is True
    assert res_ok["passed"] == 2
    assert res_ok["total"] == 2

    unsafe_code = "import os\ndef two_sum_indices(nums, target):\n    return [0, 1]\n"
    res_blocked = _evaluate_python_sample_cases(unsafe_code, "two_sum_indices", cases)
    assert res_blocked["passed"] == 0


def test_mock_interview_end_to_end_session_flow_and_isolation(monkeypatch):
    async def _fast_offline_llm(*args, **kwargs):
        return None

    monkeypatch.setattr("app.modules.mock_interview.service.generate_groq_completion", _fast_offline_llm)

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    with SessionLocal() as sync_db:
        db = _SyncAsyncSessionAdapter(sync_db)

        student_a = User(
            user_id=uuid.uuid4(),
            email="student_a@example.com",
            password_hash="hash_a",
            role="CANDIDATE",
            status="ACTIVE",
        )
        student_b = User(
            user_id=uuid.uuid4(),
            email="student_b@example.com",
            password_hash="hash_b",
            role="CANDIDATE",
            status="ACTIVE",
        )
        db.add_all([student_a, student_b])
        sync_db.commit()

        # 1. Empty resume + empty JD must fail validation cleanly
        try:
            _run_coro(
                MockInterviewService.create_session(
                    db,
                    student_a,
                    CreateMockSessionRequest(resume_text="", job_description=""),
                )
            )
            assert False, "Expected HTTPException 400 when both resume and JD are empty"
        except HTTPException as exc:
            assert exc.status_code == 400

        # 2. Generate project discussion questions
        proj_qs = _run_coro(
            MockInterviewService.generate_project_questions(
                GenerateProjectQuestionsRequest(
                    resume_text="PROJECTS\nAI Career Assistant Chatbot\nTools: Python, RAG, FastAPI",
                    job_description="Hiring Backend AI Engineer proficient in Python, FastAPI, SQL",
                    difficulty="hard",
                )
            )
        )
        assert len(proj_qs) >= 2

        # 3. Create Technical (+ Coding) session for student A
        created = _run_coro(
            MockInterviewService.create_session(
                db,
                student_a,
                CreateMockSessionRequest(
                    resume_text="PROJECTS\nAI Career Assistant\nSKILLS\nPython, FastAPI, SQL, Docker",
                    resume_filename="student_a.pdf",
                    job_description="Backend Engineer\nBuild REST APIs with Python, FastAPI, PostgreSQL, Docker.",
                    interview_format="standard",
                    interview_type="technical_coding",
                    language="English",
                    duration_minutes=30,
                    industry="Software Engineering",
                    custom_questions=["Explain how dependency injection works in FastAPI."],
                    ai_instructions=["Ask practical API design questions"],
                    project_difficulty="medium",
                    project_questions=proj_qs[:2],
                ),
            )
        )
        sess_id = created["session_id"]
        assert created["status"] == "in_progress"
        assert any(q["round"] == "coding" for q in created["questions"])
        assert any("dependency injection" in q["question_text"].lower() for q in created["questions"])

        # 4. Student B MUST NOT be able to view Student A's session
        try:
            _run_coro(MockInterviewService.get_student_session(db, student_b, sess_id))
            assert False, "Student B must receive 404 for Student A session"
        except HTTPException as exc:
            assert exc.status_code == 404

        assert _run_coro(MockInterviewService.list_sessions(db, student_b)) == []

        # 5. Student A submits verbal answers (adaptive follow-up + idempotent update)
        first_verbal = next(q for q in created["questions"] if q["round"] == "verbal")
        ans_res = _run_coro(
            MockInterviewService.submit_answer(
                db,
                student_a,
                sess_id,
                SubmitAnswerRequest(
                    question_id=first_verbal["id"],
                    answer_text="I used Depends in FastAPI to inject async DB sessions cleanly across routes.",
                ),
            )
        )
        assert 0 <= ans_res["answer"]["score"] <= 100
        assert ans_res["followup_question"] is not None
        assert ans_res["followup_question"]["is_followup"] is True

        ans_res_again = _run_coro(
            MockInterviewService.submit_answer(
                db,
                student_a,
                sess_id,
                SubmitAnswerRequest(
                    question_id=first_verbal["id"],
                    answer_text="I used Depends in FastAPI to inject async DB sessions, isolate test mocks cleanly, and reduce boilerplate by 40%.",
                ),
            )
        )
        assert ans_res_again["answered_count"] == 1

        # 6. Student A tests & submits Coding Round (supports any problem from the 5-problem bank)
        coding_q = next(q for q in ans_res_again["questions"] if q["round"] == "coding")
        coding_solutions = {
            "two_sum_indices": (
                "def two_sum_indices(nums, target):\n"
                "    lookup = {}\n"
                "    for i, val in enumerate(nums):\n"
                "        if target - val in lookup:\n"
                "            return [lookup[target - val], i]\n"
                "        lookup[val] = i\n"
            ),
            "merge_intervals": (
                "def merge_intervals(intervals):\n"
                "    if not intervals:\n"
                "        return []\n"
                "    intervals = sorted(intervals, key=lambda x: x[0])\n"
                "    merged = [list(intervals[0])]\n"
                "    for s, e in intervals[1:]:\n"
                "        if s <= merged[-1][1]:\n"
                "            merged[-1][1] = max(merged[-1][1], e)\n"
                "        else:\n"
                "            merged.append([s, e])\n"
                "    return merged\n"
            ),
            "top_k_frequent_skills": (
                "def top_k_frequent_skills(skills, k):\n"
                "    counts = {}\n"
                "    for idx, s in enumerate(skills):\n"
                "        if s not in counts:\n"
                "            counts[s] = [0, idx]\n"
                "        counts[s][0] += 1\n"
                "    ordered = sorted(counts.keys(), key=lambda x: (-counts[x][0], counts[x][1]))\n"
                "    return ordered[:k]\n"
            ),
            "is_valid_brackets": (
                "def is_valid_brackets(expr):\n"
                "    pairs = {')': '(', ']': '[', '}': '{'}\n"
                "    stack = []\n"
                "    for ch in expr:\n"
                "        if ch in '([{':\n"
                "            stack.append(ch)\n"
                "        elif ch in pairs:\n"
                "            if not stack or stack.pop() != pairs[ch]:\n"
                "                return False\n"
                "    return len(stack) == 0\n"
            ),
            "max_subarray_sum": (
                "def max_subarray_sum(nums):\n"
                "    best = cur = nums[0]\n"
                "    for x in nums[1:]:\n"
                "        cur = max(x, cur + x)\n"
                "        best = max(best, cur)\n"
                "    return best\n"
            ),
        }
        chosen_code = coding_solutions[coding_q["function_name"]]
        run_res = _run_coro(
            MockInterviewService.submit_coding(
                db,
                student_a,
                sess_id,
                CodingSubmitRequest(
                    question_id=coding_q["id"],
                    code=chosen_code,
                    language="python",
                    explanation="Optimal time/space solution with clean edge-case handling.",
                    run_only=True,
                ),
            )
        )
        assert run_res["run_only"] is True
        assert run_res["code_evaluation"]["passed"] == len(coding_q.get("sample_test_cases", []))

        submit_code_res = _run_coro(
            MockInterviewService.submit_coding(
                db,
                student_a,
                sess_id,
                CodingSubmitRequest(
                    question_id=coding_q["id"],
                    code=chosen_code,
                    language="python",
                    explanation="Optimal time/space solution with clean edge-case handling.",
                    run_only=False,
                ),
            )
        )
        assert submit_code_res["score"] >= 70

        # 7. Complete session -> generate scorecard & verify review items
        report = _run_coro(MockInterviewService.complete_session(db, student_a, sess_id))
        assert report["status"] == "completed"
        assert 0 <= report["scores"]["overall_score"] <= 100
        assert set(report["scores"]["dimensions"].keys()) == {
            "role_alignment",
            "technical_knowledge",
            "communication_clarity",
            "problem_solving",
        }
        assert len(report["strengths"]) >= 1
        assert len(report["improvements"]) >= 1
        assert any(item["answered"] and item["suggested_ideal_answer"] for item in report["review_items"])

        # 8. List & Delete own session
        listed = _run_coro(MockInterviewService.list_sessions(db, student_a))
        assert len(listed) == 1
        assert listed[0]["status"] == "completed"

        deleted = _run_coro(MockInterviewService.delete_session(db, student_a, sess_id))
        assert deleted["deleted_session_id"] == sess_id
        assert _run_coro(MockInterviewService.list_sessions(db, student_a)) == []

        # 9. Standard TTS audio endpoint & fallback checks (no voice cloning)
        async def _inline_to_thread(fn, *args, **kwargs):
            return fn(*args, **kwargs)

        monkeypatch.setattr("app.modules.mock_interview.router.asyncio.to_thread", _inline_to_thread)

        captured_tts_texts = []

        def _fake_sapi(text: str):
            captured_tts_texts.append(text)
            return b"RIFF" + (b"\x00" * 120)

        monkeypatch.setattr("app.modules.mock_interview.router._synthesize_standard_sapi_wav", _fake_sapi)
        tts_resp = _run_coro(
            mock_tts_helper(
                TTSRequest(text="[Follow-up] Walk me through your API project.", language="English"),
                student_a,
            )
        )
        assert tts_resp.media_type == "audio/wav"
        assert tts_resp.body[:4] == b"RIFF"
        assert captured_tts_texts == ["Walk me through your API project."]

        try:
            _run_coro(mock_tts_helper(TTSRequest(text="Bonjour", language="French"), student_a))
            assert False, "Non-English without backend voice should return 503 for browser fallback"
        except HTTPException as exc:
            assert exc.status_code == 503

        try:
            _run_coro(mock_tts_helper(TTSRequest(text="[Coding]   ", language="English"), student_a))
            assert False, "Empty text after bracket stripping should return 400"
        except HTTPException as exc:
            assert exc.status_code == 400

    engine.dispose()


def test_windows_sapi_standard_tts_helper():
    if sys.platform != "win32":
        return
    wav = _synthesize_standard_sapi_wav("Explain how you designed your REST API.")
    assert wav is not None
    assert wav[:4] == b"RIFF"
    assert len(wav) > 1000


def test_unique_jd_grounded_questions_and_prior_exclusion(monkeypatch):
    import json

    llm_calls = []

    async def _mock_llm(prompt: str, system_prompt: str = "", temperature: float = 0.0, **kwargs):
        llm_calls.append(
            {
                "prompt": prompt,
                "system_prompt": system_prompt,
                "temperature": temperature,
            }
        )
        call_idx = len(llm_calls)
        if "evaluate this student's mock interview" in prompt.lower():
            return json.dumps(
                {
                    "score": 88,
                    "feedback": "Good explanation of Redis TTL caching.",
                    "suggested_ideal_answer": "Use Redis cache-aside with jittered TTLs and singleflight locks.",
                    "followup_question": "You mentioned Redis caching—how would you handle cache stampede and invalidation for PostgreSQL reads under burst traffic?",
                }
            )
        if call_idx == 1:
            return json.dumps(
                [
                    {
                        "question": "How would you design connection pooling in FastAPI for high-throughput PostgreSQL queries?",
                        "topic": "FastAPI & PostgreSQL",
                        "difficulty": "medium",
                    },
                    {
                        "question": "How would you design connection pooling in FastAPI for high throughput PostgreSQL queries?",
                        "topic": "FastAPI & PostgreSQL",
                        "difficulty": "medium",
                    },
                    {
                        "question": "In your SmartQueue project, how did you isolate Redis pub/sub retries when workers crashed?",
                        "topic": "Redis & Reliability",
                        "difficulty": "medium",
                    },
                    {
                        "question": "How do you structure Docker multi-stage builds to slim FastAPI container images in CI?",
                        "topic": "Docker & CI",
                        "difficulty": "medium",
                    },
                    {
                        "question": "What observability metrics would you track first to diagnose p99 latency spikes in FastAPI?",
                        "topic": "Observability",
                        "difficulty": "medium",
                    },
                ]
            )
        return json.dumps(
            [
                {
                    "question": "How would you design connection pooling in FastAPI for high-throughput PostgreSQL queries?",
                    "topic": "FastAPI & PostgreSQL",
                    "difficulty": "medium",
                },
                {
                    "question": "How do you prevent race conditions during distributed locking in Redis across Celery workers?",
                    "topic": "Redis Concurrency",
                    "difficulty": "medium",
                },
                {
                    "question": "Explain zero-downtime PostgreSQL schema migrations for a live FastAPI billing endpoint.",
                    "topic": "Database Migrations",
                    "difficulty": "medium",
                },
                {
                    "question": "How did you benchmark asynchronous FastAPI endpoints vs blocking I/O in SmartQueue?",
                    "topic": "Performance Tuning",
                    "difficulty": "medium",
                },
            ]
        )

    monkeypatch.setattr("app.modules.mock_interview.service.generate_groq_completion", _mock_llm)

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    with SessionLocal() as sync_db:
        db = _SyncAsyncSessionAdapter(sync_db)
        student = User(
            user_id=uuid.uuid4(),
            email="unique_q_student@example.com",
            password_hash="hash_u",
            role="CANDIDATE",
            status="ACTIVE",
        )
        db.add(student)
        sync_db.commit()

        payload = CreateMockSessionRequest(
            resume_text="PROJECTS\nSmartQueue Distributed Worker\nSKILLS\nPython, FastAPI, PostgreSQL, Redis, Docker",
            job_description="Senior Backend Engineer: Build resilient FastAPI microservices backed by PostgreSQL, Redis queues, and Docker containers.",
            interview_format="standard",
            interview_type="normal",
            language="English",
            duration_minutes=15,
            industry="Software Engineering",
            project_difficulty="medium",
        )

        s1 = _run_coro(MockInterviewService.create_session(db, student, payload))
        s2 = _run_coro(MockInterviewService.create_session(db, student, payload))

        q_s1 = [q["question_text"] for q in s1["questions"]]
        q_s2 = [q["question_text"] for q in s2["questions"]]

        assert len(q_s1) >= 2
        assert len(q_s2) >= 2
        assert llm_calls[0]["temperature"] >= 0.65
        assert "SmartQueue" in llm_calls[0]["prompt"]
        assert "PostgreSQL" in llm_calls[0]["prompt"]
        assert "DO NOT REPEAT" in llm_calls[1]["prompt"]
        # Near-duplicate from session 1 must be excluded in session 2
        assert "connection pooling in FastAPI" not in " ".join(q_s2)
        assert set(q_s1).isdisjoint(set(q_s2))

        # Adaptive follow-up must use temperature >= 0.6 and return JD-aware prompt
        first_q = s2["questions"][0]
        ans = _run_coro(
            MockInterviewService.submit_answer(
                db,
                student,
                s2["session_id"],
                SubmitAnswerRequest(
                    question_id=first_q["id"],
                    answer_text="I used Redis caching in front of PostgreSQL with TTL expiry.",
                ),
            )
        )
        assert ans["followup_question"] is not None
        assert "Redis" in ans["followup_question"]["question_text"]
        assert llm_calls[-1]["temperature"] >= 0.6

    engine.dispose()


def test_offline_fallback_varies_questions_across_back_to_back_sessions(monkeypatch):
    async def _offline_llm(*args, **kwargs):
        return None

    monkeypatch.setattr("app.modules.mock_interview.service.generate_groq_completion", _offline_llm)

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    with SessionLocal() as sync_db:
        db = _SyncAsyncSessionAdapter(sync_db)
        student = User(
            user_id=uuid.uuid4(),
            email="fallback_student@example.com",
            password_hash="hash_f",
            role="CANDIDATE",
            status="ACTIVE",
        )
        db.add(student)
        sync_db.commit()

        req = CreateMockSessionRequest(
            resume_text="PROJECTS\nRealtime Analytics Engine\nSKILLS\nPython, Kafka, PostgreSQL, Docker",
            job_description="Data Platform Engineer\nDesign streaming pipelines using Python, Kafka, SQL, and Docker.",
            interview_format="standard",
            interview_type="normal",
            language="English",
            duration_minutes=15,
            industry="Data Engineering",
        )

        sess_1 = _run_coro(MockInterviewService.create_session(db, student, req))
        sess_2 = _run_coro(MockInterviewService.create_session(db, student, req))

        texts_1 = {q["question_text"] for q in sess_1["questions"]}
        texts_2 = {q["question_text"] for q in sess_2["questions"]}
        assert len(texts_1) >= 2
        assert len(texts_2) >= 2
        assert texts_1.isdisjoint(texts_2)

    engine.dispose()


def test_unlimited_questions_skip_next_and_non_it_support(monkeypatch):
    async def _offline_llm(*args, **kwargs):
        return None

    monkeypatch.setattr("app.modules.mock_interview.service.generate_groq_completion", _offline_llm)

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    with SessionLocal() as sync_db:
        db = _SyncAsyncSessionAdapter(sync_db)
        student = User(
            user_id=uuid.uuid4(),
            email="nonit_student@example.com",
            password_hash="hash_n",
            role="CANDIDATE",
            status="ACTIVE",
        )
        db.add(student)
        sync_db.commit()

        # Non-IT Finance/FP&A resume & JD even with 10-minute session (or untimed 0-minute session)
        fin_resume = (
            "WORK EXPERIENCE\n"
            "Financial Analyst — Horizon Manufacturing\n"
            "- Managed monthly P&L variance analysis, annual budgeting, and cash flow forecasting in SAP and Excel.\n"
            "SKILLS: Financial Modeling, Budgeting, Forecasting, P&L Management, Variance Analysis, SAP, GAAP\n"
        )
        fin_jd = (
            "Senior Financial Analyst (FP&A)\n"
            "Own quarterly forecasting, department budgeting, executive variance reporting, and cross-functional stakeholder reviews.\n"
            "Requirements: Financial Modeling, GAAP, Forecasting, SAP, Stakeholder Management.\n"
        )

        # Even if technical_coding was left selected, Non-IT detection must NOT inject algorithm coding puzzles
        sess = _run_coro(
            MockInterviewService.create_session(
                db,
                student,
                CreateMockSessionRequest(
                    resume_text=fin_resume,
                    job_description=fin_jd,
                    interview_format="standard",
                    interview_type="technical_coding",
                    language="English",
                    duration_minutes=10,
                    industry="Finance & Accounting",
                ),
            )
        )
        assert not any(q["round"] == "coding" for q in sess["questions"])
        assert sess["duration_minutes"] == 10

        sid = sess["session_id"]
        seen_texts = {q["question_text"] for q in sess["questions"]}

        # Move past Q1 via Next Question cleanly (marks Q1 passed unanswered for honest scoring)
        first_q = sess["questions"][0]
        next_res = _run_coro(
            MockInterviewService.advance_question(
                db, student, sid, NextQuestionRequest(current_question_id=first_q["id"])
            )
        )
        assert next_res["next_index"] == 1

        # Continue calling Next Question & Submit past initial batch up to 12 total unique Resume+JD questions
        cur_q = next_res["next_question"]
        ans_res = _run_coro(
            MockInterviewService.submit_answer(
                db,
                student,
                sid,
                SubmitAnswerRequest(
                    question_id=cur_q["id"],
                    answer_text="I led quarterly variance reviews in SAP and improved forecast accuracy by 12% across departments.",
                ),
            )
        )
        assert ans_res["answered_count"] == 1
        cur_q = ans_res["next_question"]

        for _ in range(10):
            nxt = _run_coro(
                MockInterviewService.advance_question(
                    db, student, sid, NextQuestionRequest(current_question_id=cur_q["id"])
                )
            )
            cur_q = nxt["next_question"]
            assert cur_q is not None
            seen_texts.add(cur_q["question_text"])

        assert len(seen_texts) >= 12
        # Verify Non-IT Finance questions actually reference Finance/JD domain terms
        joined_all = " ".join(seen_texts)
        assert any(tok in joined_all for tok in ("Financial", "Forecasting", "Budgeting", "SAP", "GAAP", "Variance", "Horizon Manufacturing", "P&L"))

        # Untimed session (duration_minutes=0) also works cleanly
        untimed = _run_coro(
            MockInterviewService.create_session(
                db,
                student,
                CreateMockSessionRequest(
                    resume_text=fin_resume,
                    job_description=fin_jd,
                    interview_type="normal",
                    duration_minutes=0,
                    industry="Finance & Accounting",
                ),
            )
        )
        assert untimed["duration_minutes"] == 0
        assert len(untimed["questions"]) >= 4

    engine.dispose()


def test_accurate_scoring_zero_nonanswer_and_dimensions(monkeypatch):
    async def _offline_llm(*args, **kwargs):
        return None

    monkeypatch.setattr("app.modules.mock_interview.service.generate_groq_completion", _offline_llm)

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    with SessionLocal() as sync_db:
        db = _SyncAsyncSessionAdapter(sync_db)
        student = User(
            user_id=uuid.uuid4(),
            email="scoring_student@example.com",
            password_hash="hash_s",
            role="CANDIDATE",
            status="ACTIVE",
        )
        db.add(student)
        sync_db.commit()

        req = CreateMockSessionRequest(
            resume_text="PROJECTS\nCheckout Microservice\nSKILLS: Python, FastAPI, PostgreSQL, Redis, Docker",
            job_description="Backend Engineer\nBuild REST APIs using Python, FastAPI, PostgreSQL, and Redis.",
            interview_type="normal",
            duration_minutes=10,
            industry="Software Engineering",
        )

        # 1. Zero answers submitted -> overall score & dimensions MUST be 0 (not fake 40)
        empty_sess = _run_coro(MockInterviewService.create_session(db, student, req))
        empty_report = _run_coro(MockInterviewService.complete_session(db, student, empty_sess["session_id"]))
        assert empty_report["scores"]["overall_score"] == 0
        assert all(d["score"] == 0 for d in empty_report["scores"]["dimensions"].values())

        # 2. Non-answers, fluff answers vs strong answers & Next-without-answer dilution
        sess = _run_coro(MockInterviewService.create_session(db, student, req))
        sid = sess["session_id"]
        qs = sess["questions"]

        r_idk = _run_coro(
            MockInterviewService.submit_answer(
                db, student, sid, SubmitAnswerRequest(question_id=qs[0]["id"], answer_text="I don't know")
            )
        )
        assert r_idk["answer"]["score"] <= 10

        # Refresh question list because submit_answer may insert follow-up or stay unchanged
        r_offtopic = _run_coro(
            MockInterviewService.submit_answer(
                db,
                student,
                sid,
                SubmitAnswerRequest(
                    question_id=qs[1]["id"],
                    answer_text="I really enjoy sunny mornings and walking outside with coffee before starting my day cleanly.",
                ),
            )
        )
        assert r_offtopic["answer"]["score"] <= 38

        # Advance without answering on qs[2] -> must penalize overall completion cleanly
        _run_coro(
            MockInterviewService.advance_question(
                db, student, sid, NextQuestionRequest(current_question_id=qs[2]["id"])
            )
        )

        strong_ans = (
            "In my Checkout Microservice project I used FastAPI with async SQLAlchemy connection pooling for PostgreSQL "
            "and Redis caching because burst checkout traffic caused lock contention. I added idempotency keys, "
            "reduced p95 latency by 45%, and validated edge cases under Docker integration tests."
        )
        r_strong = _run_coro(
            MockInterviewService.submit_answer(
                db, student, sid, SubmitAnswerRequest(question_id=qs[3]["id"], answer_text=strong_ans)
            )
        )
        assert r_strong["answer"]["score"] >= 70

        report = _run_coro(MockInterviewService.complete_session(db, student, sid))
        # Passed unanswered Q2 drags overall score strictly below the answered-only mean
        raw_avg = (r_idk["answer"]["score"] + r_offtopic["answer"]["score"] + r_strong["answer"]["score"]) / 3
        assert report["scores"]["overall_score"] < raw_avg
        assert report["scores"]["overall_score"] > 0

        # 3. Conversational typo non-answer ("hi idont know about this") must get score=5, helpful specific ideal answer & honest summary
        idk_sess = _run_coro(MockInterviewService.create_session(db, student, req))
        idk_q0 = idk_sess["questions"][0]
        idk_ans = _run_coro(
            MockInterviewService.submit_answer(
                db,
                student,
                idk_sess["session_id"],
                SubmitAnswerRequest(question_id=idk_q0["id"], answer_text="hi idont know about this"),
            )
        )
        assert idk_ans["answer"]["score"] == 5
        assert "do not know" in idk_ans["answer"]["feedback"].lower()
        assert "context ->" not in idk_ans["answer"]["suggested_ideal_answer"].lower()

        idk_report = _run_coro(MockInterviewService.complete_session(db, student, idk_sess["session_id"]))
        assert idk_report["scores"]["overall_score"] == 5
        assert idk_report["scores"]["dimensions"]["communication_clarity"]["score"] <= 10
        assert not any("demonstrated familiarity" in s.lower() for s in idk_report["strengths"])
        assert any("suggested ideal answers" in imp.lower() or "unanswered" in imp.lower() for imp in idk_report["improvements"])

    engine.dispose()
