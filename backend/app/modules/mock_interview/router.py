"""Student-Only Mock Interview Studio API Router."""
import asyncio
import base64
import os
import re
import subprocess
import sys
import tempfile
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.groq_client import transcribe_groq_audio
from app.common.responses import standard_success_response
from app.common.validators import read_upload_bounded, validate_audio_upload
from app.core.database import get_db_session
from app.core.security import get_current_user
from app.modules.auth.models import User
from app.modules.mock_interview.schemas import (
    CodingSubmitRequest,
    CompleteSessionRequest,
    CreateMockSessionRequest,
    GenerateProjectQuestionsRequest,
    NextQuestionRequest,
    SubmitAnswerRequest,
    TTSRequest,
)
from app.modules.mock_interview.service import MockInterviewService
from app.modules.profiles.models import Profile
from app.modules.resumes.models import Resume
from app.modules.resumes.service import extract_skills_from_text

router = APIRouter()


@router.get("/stored-resumes")
async def get_student_stored_resumes(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Return the logged-in student's stored Job360 resumes with raw text for pre-filling setup."""
    prof_res = await db.execute(select(Profile).where(Profile.user_id == current_user.user_id))
    profile = prof_res.scalar_one_or_none()
    if not profile:
        return standard_success_response([])

    res = await db.execute(
        select(Resume)
        .where(Resume.profile_id == profile.profile_id)
        .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
    )
    items = []
    for r in res.scalars().all():
        skills = (r.parsed_json or {}).get("skills") or extract_skills_from_text(r.raw_text or "")
        items.append(
            {
                "resume_id": str(r.resume_id),
                "title": r.title,
                "is_primary": bool(r.is_primary),
                "raw_text": r.raw_text or "",
                "skills": skills[:15],
            }
        )
    return standard_success_response(items)


@router.post("/parse-document")
async def parse_mock_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Extract clean text, skills, and role metadata from an uploaded PDF, DOCX, or TXT document."""
    _ = current_user
    data = await MockInterviewService.parse_document(file)
    return standard_success_response(data)


@router.post("/generate-project-questions")
async def generate_mock_project_questions(
    payload: GenerateProjectQuestionsRequest,
    current_user: User = Depends(get_current_user),
):
    """Generate tailored technical/project discussion questions from resume + JD + difficulty."""
    _ = current_user
    questions = await MockInterviewService.generate_project_questions(payload)
    return standard_success_response({"questions": questions})


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def create_mock_session(
    payload: CreateMockSessionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Create a student-only mock interview session and generate its initial question set."""
    data = await MockInterviewService.create_session(db, current_user, payload)
    return standard_success_response(data)


@router.get("/sessions")
async def list_student_mock_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """List mock interview sessions belonging strictly to the authenticated student."""
    sessions = await MockInterviewService.list_sessions(db, current_user)
    return standard_success_response(sessions)


@router.get("/sessions/{session_id}")
async def get_student_mock_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Fetch full details, active questions, or completed scorecard for a student's own session."""
    session, answers = await MockInterviewService.get_student_session(db, current_user, session_id)
    return standard_success_response(MockInterviewService.serialize_session(session, answers))


@router.post("/sessions/{session_id}/answer")
async def submit_mock_answer(
    session_id: str,
    payload: SubmitAnswerRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Save student answer, compute question feedback, and return or generate next adaptive question."""
    data = await MockInterviewService.submit_answer(db, current_user, session_id, payload)
    return standard_success_response(data)


@router.post("/sessions/{session_id}/next-question")
async def next_mock_question(
    session_id: str,
    payload: NextQuestionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Advance to the next question or dynamically generate a fresh Resume+JD question on demand."""
    data = await MockInterviewService.advance_question(db, current_user, session_id, payload)
    return standard_success_response(data)


@router.post("/sessions/{session_id}/coding-submit")
async def submit_mock_coding(
    session_id: str,
    payload: CodingSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Evaluate submitted code and approach explanation for the interactive Coding Round."""
    data = await MockInterviewService.submit_coding(db, current_user, session_id, payload)
    return standard_success_response(data)


@router.post("/sessions/{session_id}/complete")
async def complete_mock_session(
    session_id: str,
    payload: Optional[CompleteSessionRequest] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Finalize session and aggregate dimensional scores, strengths, and improvement plan."""
    _ = payload
    data = await MockInterviewService.complete_session(db, current_user, session_id)
    return standard_success_response(data)


@router.delete("/sessions/{session_id}")
async def delete_mock_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Delete a student's own mock interview session and its answers."""
    data = await MockInterviewService.delete_session(db, current_user, session_id)
    return standard_success_response(data)


def _synthesize_standard_sapi_wav(text: str) -> Optional[bytes]:
    """Synthesize standard Windows SAPI WAV audio (no voice cloning)."""
    if sys.platform != "win32" or not text.strip():
        return None
    tmp_fd, tmp_path = tempfile.mkstemp(prefix="job360_tts_", suffix=".wav")
    os.close(tmp_fd)
    try:
        b64_text = base64.b64encode(text[:2500].encode("utf-8")).decode("ascii")
        safe_path = tmp_path.replace("'", "''")
        ps_script = (
            f"$t=[System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('{b64_text}'));"
            "$s=New-Object -ComObject SAPI.SpFileStream;"
            f"$s.Open('{safe_path}',3,$false);"
            "$v=New-Object -ComObject SAPI.SpVoice;"
            "$v.AudioOutputStream=$s;"
            "$v.Rate=0;"
            "$v.Speak($t)|Out-Null;"
            "$s.Close()"
        )
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Sta",
                "-Command",
                ps_script,
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=25,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode != 0 or not os.path.exists(tmp_path):
            return None
        with open(tmp_path, "rb") as fh:
            wav_bytes = fh.read()
        if len(wav_bytes) < 64 or wav_bytes[:4] != b"RIFF":
            return None
        return wav_bytes
    except Exception:
        return None
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass


@router.post("/tts")
async def mock_tts_helper(
    payload: TTSRequest,
    current_user: User = Depends(get_current_user),
):
    """Synthesize standard interview question audio (WAV when available, 503 fallback to browser TTS; no voice cloning)."""
    _ = current_user
    clean_text = re.sub(r"^\[[^\]]+\]\s*", "", payload.text or "").strip()
    if not clean_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Text is required for TTS synthesis.",
        )

    lang_key = (payload.language or "english").strip().lower()
    if lang_key in {"english", "en", "en-us", "en-gb"}:
        wav_bytes = await asyncio.to_thread(_synthesize_standard_sapi_wav, clean_text)
        if wav_bytes:
            return Response(
                content=wav_bytes,
                media_type="audio/wav",
                headers={
                    "X-TTS-Mode": "standard_sapi_wav",
                    "Cache-Control": "no-store",
                },
            )

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Standard backend TTS unavailable; use browser Web Speech synthesis fallback.",
    )


MAX_STT_AUDIO_BYTES = 25 * 1024 * 1024  # 25 MB


@router.post("/stt")
async def mock_stt_transcribe(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Transcribe recorded microphone audio via Groq Whisper when browser speech-to-text is unavailable."""
    _ = current_user
    safe_name = validate_audio_upload(file.filename, file.content_type)
    audio_bytes = await read_upload_bounded(file, MAX_STT_AUDIO_BYTES, label="Audio clip")
    if not audio_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Audio clip is empty.")
    transcript = await transcribe_groq_audio(
        safe_name,
        audio_bytes,
        content_type=file.content_type,
    )
    if not transcript:
        return standard_success_response({"text": "", "source": "unavailable"})
    return standard_success_response({"text": transcript, "source": "groq_whisper"})
