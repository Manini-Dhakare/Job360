"""Pydantic Schemas for Student Mock Interview Studio."""
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


InterviewFormatType = Literal["standard", "voice_ai"]
InterviewCategoryType = Literal["technical_coding", "normal", "case_study"]
DifficultyLevel = Literal["easy", "medium", "hard"]


class GenerateProjectQuestionsRequest(BaseModel):
    resume_text: str = ""
    job_description: str = ""
    difficulty: str = "medium"
    industry: str = "Software Engineering"
    ai_instructions: List[str] = Field(default_factory=list)

    @field_validator("difficulty")
    @classmethod
    def _norm_diff(cls, v: str) -> str:
        low = (v or "medium").strip().lower()
        return low if low in {"easy", "medium", "hard"} else "medium"


class CreateMockSessionRequest(BaseModel):
    resume_text: str = ""
    resume_filename: Optional[str] = None
    job_description: str = ""
    interview_format: InterviewFormatType = "standard"
    interview_type: InterviewCategoryType = "technical_coding"
    language: str = "English"
    duration_minutes: int = Field(default=30, ge=0, le=120)
    industry: str = "Software Engineering"
    custom_questions: List[str] = Field(default_factory=list)
    ai_instructions: List[str] = Field(default_factory=list)
    project_difficulty: str = "medium"
    project_questions: List[str] = Field(default_factory=list)

    @field_validator("project_difficulty")
    @classmethod
    def _norm_proj_diff(cls, v: str) -> str:
        low = (v or "medium").strip().lower()
        return low if low in {"easy", "medium", "hard"} else "medium"


class SubmitAnswerRequest(BaseModel):
    question_id: str
    answer_text: str = ""
    elapsed_seconds: Optional[int] = None


class NextQuestionRequest(BaseModel):
    current_question_id: Optional[str] = None


class CodingSubmitRequest(BaseModel):
    question_id: str = Field(..., min_length=1, max_length=64)
    code: str = Field(..., max_length=20000)
    language: str = Field(default="python", max_length=40)
    explanation: str = Field(default="", max_length=10000)
    run_only: bool = False


class CompleteSessionRequest(BaseModel):
    ended_early: bool = False


class TTSRequest(BaseModel):
    text: str
    language: str = "English"
