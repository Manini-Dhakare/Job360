"""AI Career Coaching Router (Developer Squad 4)"""
from typing import Optional
from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.responses import standard_success_response
from app.core.database import get_db_session
from app.core.security import get_current_user
from app.modules.auth.models import User
from app.modules.coaching.attachments import parse_coaching_attachment
from app.modules.coaching.schemas import (
    CoachingChatRequest,
    CoachingSessionRenameRequest,
)
from app.modules.coaching.service import CoachingService

router = APIRouter()


@router.get("/sessions")
async def list_coaching_sessions(
    topic: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Fetch all saved coaching chat threads for the authenticated user."""
    sessions = await CoachingService.list_sessions(
        db, current_user, topic=topic, query=q
    )
    return standard_success_response({"sessions": sessions})


@router.get("/sessions/{session_id}")
async def get_coaching_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Fetch a single saved coaching chat thread."""
    data = await CoachingService.get_session(db, current_user, session_id=session_id)
    return standard_success_response(data)


@router.post("/attachments")
async def upload_coaching_attachment(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Parse PDF, DOCX, TXT/MD, or transcribe audio for Career Copilot context."""
    data = await parse_coaching_attachment(file)
    return standard_success_response(data)


@router.post("/chat")
async def coaching_chat(
    payload: CoachingChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Send or edit-and-resend a message in the All-in-One Career Copilot."""
    data = await CoachingService.send_message(
        db=db,
        user=current_user,
        topic=payload.topic,
        message=payload.message,
        session_id=payload.session_id,
        edit_index=payload.edit_index,
        attachments=payload.attachments,
        regenerate=payload.regenerate,
    )
    return standard_success_response(data)


@router.post("/chat/stream")
async def coaching_chat_stream(
    payload: CoachingChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Stream real-time SSE chunks from Groq while persisting conversation history."""
    prepared = await CoachingService.prepare_turn(
        db=db,
        user=current_user,
        topic=payload.topic,
        message=payload.message,
        session_id=payload.session_id,
        edit_index=payload.edit_index,
        attachments=payload.attachments,
        regenerate=payload.regenerate,
    )
    return StreamingResponse(
        CoachingService.stream_prepared_turn(prepared),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.patch("/sessions/{session_id}")
async def rename_coaching_session(
    session_id: str,
    payload: CoachingSessionRenameRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Rename a saved coaching chat thread."""
    data = await CoachingService.rename_session(
        db, current_user, session_id=session_id, title=payload.title
    )
    return standard_success_response(data)


@router.delete("/sessions/{session_id}")
async def delete_coaching_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Delete a saved coaching chat thread."""
    data = await CoachingService.delete_session(db, current_user, session_id=session_id)
    return standard_success_response(data)
