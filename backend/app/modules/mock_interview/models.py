"""Mock Interview Studio Database Models (Student-Only Practice Sessions)."""
from datetime import datetime, timezone
import uuid
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.core.db_types import GUID, JSONType


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class MockInterviewSession(Base):
    __tablename__ = "mock_interview_sessions"

    session_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    student_id = Column(GUID(), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False, default="Mock Interview Session")
    resume_filename = Column(String(255), nullable=True)
    resume_text = Column(Text, nullable=False, default="")
    job_description = Column(Text, nullable=False, default="")
    interview_format = Column(String(40), nullable=False, default="standard")  # standard | voice_ai
    interview_type = Column(String(40), nullable=False, default="technical_coding")  # technical_coding | normal | case_study
    language = Column(String(60), nullable=False, default="English")
    duration_minutes = Column(Integer, nullable=False, default=30)
    industry = Column(String(100), nullable=False, default="Software Engineering")
    custom_questions = Column(JSONType(), nullable=False, default=list)
    ai_instructions = Column(JSONType(), nullable=False, default=list)
    project_difficulty = Column(String(20), nullable=False, default="medium")
    project_questions = Column(JSONType(), nullable=False, default=list)
    questions = Column(JSONType(), nullable=False, default=list)
    scores = Column(JSONType(), nullable=True)
    strengths = Column(JSONType(), nullable=False, default=list)
    improvements = Column(JSONType(), nullable=False, default=list)
    status = Column(String(30), nullable=False, default="in_progress", index=True)  # in_progress | completed
    started_at = Column(DateTime, default=_utc_now, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utc_now, nullable=False)

    answer_rows = relationship(
        "MockInterviewAnswer",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="MockInterviewAnswer.created_at",
    )


class MockInterviewAnswer(Base):
    __tablename__ = "mock_interview_answers"

    answer_id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    session_id = Column(GUID(), ForeignKey("mock_interview_sessions.session_id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(GUID(), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = Column(String(64), nullable=False, index=True)
    round_type = Column(String(30), nullable=False, default="verbal")  # verbal | coding | case_study
    question_text = Column(Text, nullable=False)
    answer_text = Column(Text, nullable=False, default="")
    code_submission = Column(Text, nullable=True)
    code_language = Column(String(40), nullable=True)
    code_evaluation = Column(JSONType(), nullable=True)
    score = Column(Integer, nullable=False, default=0)
    feedback = Column(Text, nullable=False, default="")
    suggested_ideal_answer = Column(Text, nullable=False, default="")
    followups_used = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=_utc_now, nullable=False)

    session = relationship("MockInterviewSession", back_populates="answer_rows")
