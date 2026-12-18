"""Skill Assessments Service Layer (Quiz Catalog, AI Sessions, Topic Breakdown, Badges & History)."""
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assessments.ai_generator import (
    build_custom_quiz_identity,
    generate_quiz_questions,
    normalize_difficulty,
)
from app.modules.assessments.attempt_models import AssessmentAttempt, AssessmentSession
from app.modules.assessments.quiz_bank import (
    ALL_QUIZ_BANKS,
    PASS_THRESHOLD_PERCENT,
    QUIZ_BANK,
    resolve_quiz_by_id,
    resolve_quiz_questions,
)
from app.modules.assessments.recommendations import build_resume_recommendations
from app.modules.auth.models import User
from app.modules.profiles.models import Profile
from app.modules.resumes.models import Resume


def _normalize_selected_index(raw_val: Any, option_count: int) -> Optional[int]:
    if isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, int) and 0 <= raw_val < option_count:
        return raw_val
    return None


def _sanitize_questions(questions: List[Dict[str, Any]], default_skill: str) -> List[Dict[str, Any]]:
    """Strip answer_index and explanation before sending questions to the frontend."""
    return [
        {
            "id": item["id"],
            "topic": item.get("topic", default_skill),
            "question": item["question"],
            "options": list(item["options"]),
        }
        for item in questions
    ]


def _build_question_review(
    questions: List[Dict[str, Any]],
    default_skill: str,
    answers: Dict[str, Any],
) -> tuple[int, int, List[Dict[str, Any]]]:
    """Grade answers against questions and build per-question explanations."""
    review: List[Dict[str, Any]] = []
    correct_count = 0

    for item in questions:
        options = list(item.get("options") or [])
        correct_idx = int(item["answer_index"])
        selected_idx = _normalize_selected_index(answers.get(item["id"]), len(options))
        is_correct = selected_idx is not None and selected_idx == correct_idx
        if is_correct:
            correct_count += 1
        review.append(
            {
                "id": item["id"],
                "topic": item.get("topic", default_skill),
                "question": item["question"],
                "options": options,
                "selected_index": selected_idx,
                "correct_index": correct_idx,
                "is_correct": is_correct,
                "explanation": item.get("explanation", ""),
            }
        )

    return correct_count, len(questions), review


def _compute_topic_breakdown(review: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate per-topic strengths and weak spots from a graded question review."""
    grouped: Dict[str, Dict[str, int]] = {}
    for item in review:
        topic = (item.get("topic") or "General").strip() or "General"
        bucket = grouped.setdefault(topic, {"correct": 0, "total": 0})
        bucket["total"] += 1
        if item.get("is_correct"):
            bucket["correct"] += 1

    topics: List[Dict[str, Any]] = []
    strong_topics: List[str] = []
    weak_topics: List[str] = []

    for topic, counts in grouped.items():
        total = counts["total"]
        correct = counts["correct"]
        percent = round((correct / total) * 100) if total else 0
        if percent >= 70:
            topic_status = "strong"
            strong_topics.append(f"{topic} ({correct}/{total})")
        elif percent >= 50:
            topic_status = "developing"
        else:
            topic_status = "weak"
            weak_topics.append(f"{topic} ({correct}/{total})")

        topics.append(
            {
                "topic": topic,
                "correct": correct,
                "total": total,
                "percent": percent,
                "status": topic_status,
            }
        )

    parts: List[str] = []
    if strong_topics:
        parts.append(f"Strong in {', '.join(strong_topics[:2])}")
    if weak_topics:
        parts.append(f"Needs practice in {', '.join(weak_topics[:2])}")
    summary = " • ".join(parts) if parts else "Balanced performance across tested topics."

    return {
        "topics": topics,
        "strong_topics": strong_topics,
        "weak_topics": weak_topics,
        "summary": summary,
    }


def _extract_attempt_payload(row: AssessmentAttempt) -> Dict[str, Any]:
    """Read both Phase 1 flat answers dicts and Phase 2 versioned attempt snapshots safely."""
    raw = row.answers_json if isinstance(row.answers_json, dict) else {}
    if "_v" in raw:
        return {
            "answers": raw.get("answers") if isinstance(raw.get("answers"), dict) else {},
            "questions": raw.get("questions") if isinstance(raw.get("questions"), list) else None,
            "difficulty": normalize_difficulty(raw.get("difficulty")),
            "timer_minutes": int(raw.get("timer_minutes") or 0),
            "time_spent_seconds": raw.get("time_spent_seconds"),
            "source": str(raw.get("source") or "bank"),
        }
    return {
        "answers": raw,
        "questions": None,
        "difficulty": "medium",
        "timer_minutes": 0,
        "time_spent_seconds": None,
        "source": "bank",
    }


def _serialize_attempt_summary(row: AssessmentAttempt) -> Dict[str, Any]:
    meta = _extract_attempt_payload(row)
    return {
        "attempt_id": str(row.attempt_id),
        "quiz_id": row.quiz_id,
        "title": row.quiz_title,
        "skill": row.skill,
        "score": round(float(row.score), 1),
        "correct": row.correct_count,
        "total": row.total_questions,
        "passed": bool(row.passed),
        "badge": row.badge,
        "difficulty": meta["difficulty"],
        "timer_minutes": meta["timer_minutes"],
        "time_spent_seconds": meta["time_spent_seconds"],
        "source": meta["source"],
        "submitted_at": row.submitted_at.isoformat() if row.submitted_at else None,
    }


class AssessmentService:
    """Service layer for scenario-based assessments, AI generation, topic breakdown, and badges."""

    @staticmethod
    def list_quizzes() -> List[Dict[str, Any]]:
        """Return sanitized quiz catalog without exposing answer keys."""
        sanitized: List[Dict[str, Any]] = []
        for q in ALL_QUIZ_BANKS:
            easy_qs = resolve_quiz_questions(q["quiz_id"], "easy")
            medium_qs = resolve_quiz_questions(q["quiz_id"], "medium")
            hard_qs = resolve_quiz_questions(q["quiz_id"], "hard")
            sanitized.append(
                {
                    "quiz_id": q["quiz_id"],
                    "stream": q.get("stream", "it"),
                    "title": q["title"],
                    "skill": q["skill"],
                    "description": q.get("description", ""),
                    "question_count": len(medium_qs),
                    "pass_threshold": PASS_THRESHOLD_PERCENT,
                    "difficulty": "medium",
                    "timer_minutes": 0,
                    "source": "bank",
                    "questions": _sanitize_questions(medium_qs, q["skill"]),
                    "questions_by_difficulty": {
                        "easy": _sanitize_questions(easy_qs, q["skill"]),
                        "medium": _sanitize_questions(medium_qs, q["skill"]),
                        "hard": _sanitize_questions(hard_qs, q["skill"]),
                    },
                }
            )
        return sanitized

    @staticmethod
    async def generate_quiz(
        *,
        db: AsyncSession,
        user: User,
        quiz_id: Optional[str] = None,
        custom_skill: Optional[str] = None,
        job_description: Optional[str] = None,
        difficulty: str = "medium",
        timer_minutes: int = 0,
        prefer_fresh_ai: bool = True,
    ) -> Dict[str, Any]:
        """Create a server-side quiz session (fresh AI, custom skill/JD, or curated bank)."""
        norm_difficulty = normalize_difficulty(difficulty)
        clean_timer = max(0, min(int(timer_minutes or 0), 120))
        cleaned_skill = " ".join((custom_skill or "").strip().split())
        cleaned_jd = " ".join((job_description or "").strip().split())

        if cleaned_skill or cleaned_jd:
            target_quiz_id, title, skill = build_custom_quiz_identity(cleaned_skill, cleaned_jd)
            description = (
                f"AI-tailored {norm_difficulty} assessment generated for {skill}"
                + (" & pasted Job Description." if cleaned_jd else ".")
            )
            questions, source, fallback_used = await generate_quiz_questions(
                skill=skill,
                difficulty=norm_difficulty,
                job_description=cleaned_jd or None,
                fallback_questions=None,
                id_prefix=f"ai-{uuid.uuid4().hex[:6]}",
            )
            if not questions:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Live AI quiz generation is temporarily busy. Please try again shortly or take one of the 18 curated skill tracks.",
                )
            notice = None
        else:
            bank_quiz = resolve_quiz_by_id(quiz_id or "")
            if not bank_quiz:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Provide a valid quiz_id or a custom skill / job description.",
                )
            target_quiz_id = bank_quiz["quiz_id"]
            title = bank_quiz["title"]
            skill = bank_quiz["skill"]
            description = bank_quiz.get("description", "")

            level_bank = resolve_quiz_questions(target_quiz_id, norm_difficulty)
            if prefer_fresh_ai:
                questions, source, fallback_used = await generate_quiz_questions(
                    skill=skill,
                    difficulty=norm_difficulty,
                    fallback_questions=level_bank,
                    id_prefix=f"ai-{target_quiz_id}-{uuid.uuid4().hex[:6]}",
                )
                eff_difficulty = norm_difficulty
                notice = (
                    f"AI generation is temporarily busy — loaded our curated {norm_difficulty.title()}-level bank instead."
                    if fallback_used
                    else None
                )
            else:
                questions = [dict(q, options=list(q["options"])) for q in level_bank]
                source = "bank"
                fallback_used = False
                eff_difficulty = norm_difficulty
                notice = None
        if cleaned_skill or cleaned_jd:
            eff_difficulty = norm_difficulty

        session_row = AssessmentSession(
            user_id=user.user_id,
            quiz_id=target_quiz_id,
            quiz_title=title,
            skill=skill,
            difficulty=eff_difficulty,
            timer_minutes=clean_timer,
            source=source,
            questions_json=questions,
        )
        db.add(session_row)
        await db.commit()
        await db.refresh(session_row)

        return {
            "session_id": str(session_row.session_id),
            "quiz_id": target_quiz_id,
            "title": title,
            "skill": skill,
            "description": description,
            "difficulty": eff_difficulty,
            "timer_minutes": clean_timer,
            "source": source,
            "fallback_used": fallback_used,
            "notice": notice,
            "question_count": len(questions),
            "pass_threshold": PASS_THRESHOLD_PERCENT,
            "questions": _sanitize_questions(questions, skill),
        }

    @staticmethod
    async def submit_quiz(
        db: AsyncSession,
        user: User,
        quiz_id: str,
        answers: Dict[str, int],
        *,
        session_id: Optional[str] = None,
        difficulty: Optional[str] = None,
        timer_minutes: int = 0,
        time_spent_seconds: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Grade a quiz attempt (static bank or AI session), persist score & badge, return breakdown."""
        session_row: Optional[AssessmentSession] = None
        if session_id:
            try:
                parsed_sid = uuid.UUID(str(session_id))
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid session_id format.",
                ) from exc

            stmt = select(AssessmentSession).where(
                AssessmentSession.session_id == parsed_sid,
                AssessmentSession.user_id == user.user_id,
            )
            if db.bind and db.bind.dialect.name != "sqlite":
                stmt = stmt.with_for_update()
            session_row = (await db.execute(stmt)).scalar_one_or_none()
            if not session_row:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Assessment session not found.",
                )

            raw_session_q = session_row.questions_json
            if isinstance(raw_session_q, dict) and raw_session_q.get("_completed"):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This assessment session has already been submitted.",
                )

            eff_timer = int(session_row.timer_minutes or 0)
            if eff_timer > 0 and session_row.created_at:
                deadline = session_row.created_at + timedelta(minutes=eff_timer, seconds=60)
                if datetime.utcnow() > deadline:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Assessment session timer has expired.",
                    )

            target_quiz_id = session_row.quiz_id
            quiz_title = session_row.quiz_title
            skill = session_row.skill
            questions = list(raw_session_q or []) if isinstance(raw_session_q, list) else []
            eff_difficulty = normalize_difficulty(session_row.difficulty)
            eff_source = session_row.source or "ai"
        else:
            quiz = resolve_quiz_by_id(quiz_id)
            if not quiz:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Assessment quiz not found.",
                )
            target_quiz_id = quiz["quiz_id"]
            quiz_title = quiz["title"]
            skill = quiz["skill"]
            eff_difficulty = normalize_difficulty(difficulty)
            questions = resolve_quiz_questions(target_quiz_id, eff_difficulty)
            eff_timer = max(0, int(timer_minutes or 0))
            eff_source = "bank"

        clean_answers: Dict[str, int] = {}
        valid_ids = {item["id"]: len(item["options"]) for item in questions}
        for qid, raw_choice in (answers or {}).items():
            if qid in valid_ids:
                idx = _normalize_selected_index(raw_choice, valid_ids[qid])
                if idx is not None:
                    clean_answers[qid] = idx

        correct_count, total, review = _build_question_review(questions, skill, clean_answers)
        topic_breakdown = _compute_topic_breakdown(review)
        score = round((correct_count / total) * 100, 1) if total else 0.0
        passed = score >= PASS_THRESHOLD_PERCENT
        badge = f"Verified {skill} Badge" if passed else None

        answers_payload: Dict[str, Any] = {
            "_v": 2,
            "answers": clean_answers,
            "difficulty": eff_difficulty,
            "timer_minutes": eff_timer,
            "time_spent_seconds": time_spent_seconds,
            "source": eff_source,
        }
        if eff_source not in ("bank",):
            # Persist AI-generated/custom questions snapshot so View Review works reliably later.
            answers_payload["questions"] = questions

        attempt = AssessmentAttempt(
            user_id=user.user_id,
            quiz_id=target_quiz_id,
            quiz_title=quiz_title,
            skill=skill,
            score=score,
            correct_count=correct_count,
            total_questions=total,
            passed=passed,
            badge=badge,
            answers_json=answers_payload,
        )
        db.add(attempt)
        await db.flush()
        if session_row is not None:
            session_row.questions_json = {
                "_completed": True,
                "attempt_id": str(attempt.attempt_id),
            }
        await db.commit()
        await db.refresh(attempt)

        return {
            **_serialize_attempt_summary(attempt),
            "topic_breakdown": topic_breakdown,
            "review": review,
        }

    @staticmethod
    async def get_history(
        db: AsyncSession,
        user: User,
        *,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """Return all earned Verified Skill Badges and persisted attempt history for the user."""
        stmt = (
            select(AssessmentAttempt)
            .where(AssessmentAttempt.user_id == user.user_id)
            .order_by(AssessmentAttempt.submitted_at.desc())
        )
        rows = (await db.execute(stmt)).scalars().all()

        attempts_by_quiz: Dict[str, int] = {}
        best_badges: Dict[str, Dict[str, Any]] = {}

        for row in rows:
            attempts_by_quiz[row.quiz_id] = attempts_by_quiz.get(row.quiz_id, 0) + 1
            if not row.passed or not row.badge:
                continue
            existing = best_badges.get(row.quiz_id)
            row_score = round(float(row.score), 1)
            row_iso = row.submitted_at.isoformat() if row.submitted_at else None
            if not existing:
                best_badges[row.quiz_id] = {
                    "quiz_id": row.quiz_id,
                    "skill": row.skill,
                    "badge": row.badge,
                    "best_score": row_score,
                    "earned_at": row_iso,
                }
            elif row_score > existing["best_score"]:
                existing["best_score"] = row_score
                existing["earned_at"] = row_iso

        badges = [
            {**b, "attempts_count": attempts_by_quiz.get(b["quiz_id"], 1)}
            for b in best_badges.values()
        ]
        safe_offset = max(0, offset)
        effective_limit = limit if limit is not None else 100
        sliced_rows = rows[safe_offset : safe_offset + effective_limit]
        attempts = [_serialize_attempt_summary(r) for r in sliced_rows]
        result: Dict[str, Any] = {"badges": badges, "attempts": attempts}
        if limit is not None:
            result["total_attempts"] = len(rows)
            result["has_more"] = (safe_offset + len(attempts)) < len(rows)
        return result

    @staticmethod
    async def get_recommendations(db: AsyncSession, user: User) -> Dict[str, Any]:
        """Recommend IT or Non-IT quizzes from the user's primary resume, target role, and earned badges."""
        prof_stmt = select(Profile).where(Profile.user_id == user.user_id)
        profile = (await db.execute(prof_stmt)).scalar_one_or_none()

        resume: Optional[Resume] = None
        if profile:
            res_stmt = (
                select(Resume)
                .where(Resume.profile_id == profile.profile_id)
                .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
            )
            resume = (await db.execute(res_stmt)).scalars().first()

        history = await AssessmentService.get_history(db, user)
        earned_by_quiz = {b["quiz_id"]: b for b in history.get("badges", [])}

        parsed_json = (resume.parsed_json or {}) if resume and isinstance(resume.parsed_json, dict) else {}
        skills = parsed_json.get("skills") if isinstance(parsed_json.get("skills"), list) else []

        return build_resume_recommendations(
            skills=skills,
            target_role=profile.target_role if profile else None,
            headline=profile.headline if profile else None,
            raw_text=resume.raw_text if resume else None,
            resume_title=resume.title if resume else None,
            has_resume=resume is not None,
            earned_badges_by_quiz_id=earned_by_quiz,
        )

    @staticmethod
    async def get_attempt_detail(
        db: AsyncSession,
        user: User,
        attempt_id: str,
    ) -> Dict[str, Any]:
        """Load full Q&A review, topic breakdown & explanations for a saved attempt."""
        try:
            parsed_id = uuid.UUID(str(attempt_id))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid attempt_id format.",
            ) from exc

        stmt = select(AssessmentAttempt).where(
            AssessmentAttempt.attempt_id == parsed_id,
            AssessmentAttempt.user_id == user.user_id,
        )
        attempt = (await db.execute(stmt)).scalar_one_or_none()
        if not attempt:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment attempt not found.",
            )

        meta = _extract_attempt_payload(attempt)
        questions: List[Dict[str, Any]] = []
        if meta["questions"]:
            questions = meta["questions"]
        else:
            questions = resolve_quiz_questions(attempt.quiz_id, meta["difficulty"])
            if attempt.total_questions and 0 < attempt.total_questions < len(questions):
                questions = questions[: attempt.total_questions]

        review: List[Dict[str, Any]] = []
        if questions:
            _, _, review = _build_question_review(questions, attempt.skill, meta["answers"])
        topic_breakdown = _compute_topic_breakdown(review)

        return {
            **_serialize_attempt_summary(attempt),
            "topic_breakdown": topic_breakdown,
            "review": review,
        }

    @staticmethod
    async def delete_attempt(
        db: AsyncSession,
        user: User,
        attempt_id: str,
    ) -> Dict[str, Any]:
        """Delete a single attempt owned by the user and return refreshed badges & history."""
        try:
            parsed_id = uuid.UUID(str(attempt_id))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid attempt_id format.",
            ) from exc

        stmt = select(AssessmentAttempt).where(
            AssessmentAttempt.attempt_id == parsed_id,
            AssessmentAttempt.user_id == user.user_id,
        )
        attempt = (await db.execute(stmt)).scalar_one_or_none()
        if not attempt:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment attempt not found.",
            )

        await db.delete(attempt)
        await db.commit()

        history = await AssessmentService.get_history(db, user)
        return {
            "deleted_attempt_id": str(parsed_id),
            **history,
        }
