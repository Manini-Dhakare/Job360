"""Coaching Schemas (Section 9.2)"""
from typing import List, Optional
from pydantic import BaseModel, Field, UUID4


class CoachingAttachmentInput(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    file_type: str = Field(default="document", max_length=32)
    extracted_text: str = Field(..., min_length=1, max_length=8000)


class CoachingAttachmentMeta(BaseModel):
    filename: str
    file_type: str
    char_count: int = 0


class CoachingChatRequest(BaseModel):
    session_id: Optional[UUID4] = None
    topic: str = "Career Copilot"
    message: str = Field(default="", max_length=12000)
    edit_index: Optional[int] = Field(default=None, ge=0)
    regenerate: bool = False
    attachments: List[CoachingAttachmentInput] = Field(default_factory=list, max_length=3)


class CoachingSessionRenameRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)


class CoachingMessageItem(BaseModel):
    role: str
    content: str
    attachments: List[CoachingAttachmentMeta] = []
    provider: Optional[str] = None
    created_at: Optional[str] = None


class CoachingSessionOut(BaseModel):
    session_id: str
    title: str
    topic: str
    message_count: int = 0
    messages: List[CoachingMessageItem] = []
    action_items: List[str] = []
    updated_at: Optional[str] = None


class CoachingChatData(BaseModel):
    session_id: str
    title: str
    topic: str
    reply: str
    provider: str
    messages: List[CoachingMessageItem] = []
    updated_at: Optional[str] = None


class CoachingSessionsData(BaseModel):
    sessions: List[CoachingSessionOut] = []


class CoachingDeleteData(BaseModel):
    deleted_session_id: str
