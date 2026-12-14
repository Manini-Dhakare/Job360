"""Assessment Attempt & Session Persistence Models (assessment_attempts, assessment_sessions)."""
import uuid
from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String
from app.core.database import Base
from app.core.db_types import GUID, JSONType


class AssessmentSession(Base):
    """Server-side active quiz session keeping generated questions & answer keys private."""

    __tablename__ = "assessment_sessions"

    session_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.user_id"), nullable=False, index=True)
    quiz_id = Column(String(64), nullable=False, index=True)
    quiz_title = Column(String(160), nullable=False)
    skill = Column(String(120), nullable=False)
    difficulty = Column(String(24), default="medium", nullable=False)
    timer_minutes = Column(Integer, default=0, nullable=False)
    source = Column(String(32), default="bank", nullable=False)
    questions_json = Column(JSONType(), default=list)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class AssessmentAttempt(Base):
    __tablename__ = "assessment_attempts"

    attempt_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.user_id"), nullable=False, index=True)
    quiz_id = Column(String(64), nullable=False, index=True)
    quiz_title = Column(String(160), nullable=False)
    skill = Column(String(120), nullable=False)
    score = Column(Float, nullable=False)
    correct_count = Column(Integer, nullable=False)
    total_questions = Column(Integer, nullable=False)
    passed = Column(Boolean, default=False, nullable=False)
    badge = Column(String(160), nullable=True)
    answers_json = Column(JSONType(), default=dict)
    submitted_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
