"""Pydantic Schemas for Student Mock Interview Studio."""
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


InterviewFormatType = Literal["standard", "voice_ai"]
InterviewCategoryType = Literal["technical_coding", "normal", "case_study"]
DifficultyLevel = Literal["easy", "medium", "hard"]


class GenerateProjectQuestionsRequest(BaseModel):
    resume_text: str = Field(default="", max_length=60000)
    job_description: str = Field(default="", max_length=30000)
    difficulty: str = Field(default="medium", max_length=20)
    industry: str = Field(default="Software Engineering", max_length=120)
    ai_instructions: List[str] = Field(default_factory=list, max_length=15)

    @field_validator("difficulty")
    @classmethod
    def _norm_diff(cls, v: str) -> str:
        low = (v or "medium").strip().lower()
        return low if low in {"easy", "medium", "hard"} else "medium"


class CreateMockSessionRequest(BaseModel):
    resume_text: str = Field(default="", max_length=60000)
    resume_filename: Optional[str] = Field(default=None, max_length=255)
    job_description: str = Field(default="", max_length=30000)
    interview_format: InterviewFormatType = "standard"
    interview_type: InterviewCategoryType = "technical_coding"
    language: str = Field(default="English", max_length=40)
    duration_minutes: int = Field(default=30, ge=0, le=120)
    industry: str = Field(default="Software Engineering", max_length=120)
    custom_questions: List[str] = Field(default_factory=list, max_length=20)
    ai_instructions: List[str] = Field(default_factory=list, max_length=15)
    project_difficulty: str = Field(default="medium", max_length=20)
    project_questions: List[str] = Field(default_factory=list, max_length=15)

    @field_validator("project_difficulty")
    @classmethod
    def _norm_proj_diff(cls, v: str) -> str:
        low = (v or "medium").strip().lower()
        return low if low in {"easy", "medium", "hard"} else "medium"


class SubmitAnswerRequest(BaseModel):
    question_id: str = Field(..., min_length=1, max_length=64)
    answer_text: str = Field(default="", max_length=12000)
    elapsed_seconds: Optional[int] = Field(default=None, ge=0, le=14400)


class NextQuestionRequest(BaseModel):
    current_question_id: Optional[str] = Field(default=None, max_length=64)


class CodingSubmitRequest(BaseModel):
    question_id: str = Field(..., min_length=1, max_length=64)
    code: str = Field(..., max_length=20000)
    language: str = Field(default="python", max_length=40)
    explanation: str = Field(default="", max_length=10000)
    run_only: bool = False


class CompleteSessionRequest(BaseModel):
    ended_early: bool = False


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    language: str = Field(default="English", max_length=40)
