"""Assessments Schemas (Section 9.2)"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AssessmentSubmitRequest(BaseModel):
    answers: List[Dict[str, Any]]


class QuizGenerateRequest(BaseModel):
    quiz_id: Optional[str] = None
    custom_skill: Optional[str] = Field(default=None, max_length=160)
    job_description: Optional[str] = Field(default=None, max_length=6000)
    difficulty: str = "medium"
    timer_minutes: int = Field(default=0, ge=0, le=120)
    prefer_fresh_ai: bool = True


class QuizSubmitRequest(BaseModel):
    quiz_id: str
    answers: Dict[str, int] = Field(default_factory=dict)
    session_id: Optional[str] = None
    difficulty: Optional[str] = None
    timer_minutes: int = Field(default=0, ge=0, le=120)
    time_spent_seconds: Optional[int] = Field(default=None, ge=0, le=7200)
