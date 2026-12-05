"""Unit tests for Stage 2 coaching attachments (PDF, DOCX, TXT, Audio) and chat integration."""
import io
import logging
import fitz
import httpx
import pytest
from docx import Document
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.ai import groq_client
from app.core.database import Base, get_db_session
from app.core.security import get_current_user
from app.main import app as fastapi_app
from app.modules.auth.models import User
import app.modules.profiles.models  # noqa: F401
import app.modules.resumes.models  # noqa: F401
import app.modules.coaching.models  # noqa: F401
from app.modules.coaching import attachments as attachments_mod
from app.modules.coaching import service as coaching_service_mod


class _FakeResponse:
    def __init__(self, status_code: int, json_data=None, text: str = ""):
        self.status_code = status_code
        self._json_data = json_data or {}
        self.text = text

    def json(self):
        return self._json_data


def _make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    buf = doc.tobytes()
    doc.close()
    return buf


def _make_docx_bytes(paragraph_text: str, table_cell: str) -> bytes:
    doc = Document()
    doc.add_paragraph(paragraph_text)
    tbl = doc.add_table(rows=1, cols=1)
    tbl.cell(0, 0).text = table_cell
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_transcribe_groq_audio_success_and_error_logging(monkeypatch, caplog):
    monkeypatch.setattr(groq_client.settings, "GROQ_API_KEY", "gsk_audio_secret")

    async def fake_post_ok(self, url, headers=None, files=None, data=None):
        assert data["model"] == "whisper-large-v3-turbo"
        return _FakeResponse(200, {"text": "  I built scalable Python APIs.  "})

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post_ok)
    ok_text = await groq_client.transcribe_groq_audio("answer.mp3", b"fake-audio-bytes")
    assert ok_text == "I built scalable Python APIs."

    async def fake_post_err(self, url, headers=None, files=None, data=None):
        return _FakeResponse(400, text="bad audio")

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post_err)
    with caplog.at_level(logging.WARNING, logger="job360"):
        err_text = await groq_client.transcribe_groq_audio("answer.mp3", b"fake-audio-bytes")
    assert err_text is None
    assert "HTTP 400" in caplog.text
    assert "gsk_audio_secret" not in caplog.text


@pytest.mark.asyncio
async def test_coaching_attachments_upload_and_chat_persistence(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_maker() as seed_db:
        user = User(email="attach@example.in", password_hash="hashed")
        seed_db.add(user)
        await seed_db.commit()
        await seed_db.refresh(user)

    async def override_get_db():
        async with session_maker() as db:
            yield db

    async def override_current_user():
        return user

    async def fake_transcribe(filename, content, **kwargs):
        return "Candidate spoken mock interview answer about FastAPI caching."

    captured_calls = []

    async def fake_groq(prompt=None, *, messages=None, **kwargs):
        captured_calls.append(messages)
        return f"Prep plan #{len(captured_calls)}"

    monkeypatch.setattr(attachments_mod, "transcribe_groq_audio", fake_transcribe)
    monkeypatch.setattr(coaching_service_mod, "generate_groq_completion", fake_groq)

    prev_db = fastapi_app.dependency_overrides.get(get_db_session)
    prev_user = fastapi_app.dependency_overrides.get(get_current_user)
    fastapi_app.dependency_overrides[get_db_session] = override_get_db
    fastapi_app.dependency_overrides[get_current_user] = override_current_user

    try:
        async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as client:
            # 1. PDF upload
            pdf_bytes = _make_pdf_bytes("Senior Python Developer JD: FastAPI, Redis, Docker")
            pdf_res = await client.post(
                "/api/v1/coaching/attachments",
                files={"file": ("job_desc.pdf", pdf_bytes, "application/pdf")},
            )
            assert pdf_res.status_code == 200
            pdf_data = pdf_res.json()["data"]
            assert pdf_data["file_type"] == "pdf"
            assert "FastAPI" in pdf_data["extracted_text"]

            # 2. DOCX upload (paragraphs + tables)
            docx_bytes = _make_docx_bytes("Resume Header", "Built PyTorch RAG Pipeline")
            docx_res = await client.post(
                "/api/v1/coaching/attachments",
                files={
                    "file": (
                        "my_resume.docx",
                        docx_bytes,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                },
            )
            assert docx_res.status_code == 200
            docx_data = docx_res.json()["data"]
            assert docx_data["file_type"] == "docx"
            assert "Built PyTorch RAG Pipeline" in docx_data["extracted_text"]

            # 3. Audio upload via Groq Whisper
            audio_res = await client.post(
                "/api/v1/coaching/attachments",
                files={"file": ("intro.mp3", b"ID3-audio-data", "audio/mpeg")},
            )
            assert audio_res.status_code == 200
            assert audio_res.json()["data"]["file_type"] == "audio"
            assert "FastAPI caching" in audio_res.json()["data"]["extracted_text"]

            # 4. Unsupported file rejected
            bad_res = await client.post(
                "/api/v1/coaching/attachments",
                files={"file": ("script.exe", b"MZ", "application/octet-stream")},
            )
            assert bad_res.status_code == 400

            # 5. Send chat with attached resume + JD (even with blank message or custom prompt)
            chat_res = await client.post(
                "/api/v1/coaching/chat",
                json={
                    "message": "My interview is in 2 days — give me a prep plan",
                    "attachments": [
                        {
                            "filename": docx_data["filename"],
                            "file_type": docx_data["file_type"],
                            "extracted_text": docx_data["extracted_text"],
                        },
                        {
                            "filename": pdf_data["filename"],
                            "file_type": pdf_data["file_type"],
                            "extracted_text": pdf_data["extracted_text"],
                        },
                    ],
                },
            )
            assert chat_res.status_code == 200
            chat_data = chat_res.json()["data"]
            sid = chat_data["session_id"]
            assert len(chat_data["messages"][0]["attachments"]) == 2
            # Client payload stays lightweight (does not echo raw attachment_context)
            assert "attachment_context" not in chat_data["messages"][0]
            assert "Built PyTorch RAG Pipeline" in captured_calls[0][-1]["content"]
            assert "Senior Python Developer JD" in captured_calls[0][-1]["content"]

            # 6. Follow-up turn still has prior attachment context in Groq history
            follow_res = await client.post(
                "/api/v1/coaching/chat",
                json={"session_id": sid, "message": "Give me 3 Redis questions for it"},
            )
            assert follow_res.status_code == 200
            assert "Senior Python Developer JD" in captured_calls[1][1]["content"]

            # 7. Edit & Resend on Turn 0 preserves attachments
            edit_res = await client.post(
                "/api/v1/coaching/chat",
                json={
                    "session_id": sid,
                    "message": "Focus only on Docker questions",
                    "edit_index": 0,
                },
            )
            assert edit_res.status_code == 200
            assert len(edit_res.json()["data"]["messages"][0]["attachments"]) == 2
            assert "Senior Python Developer JD" in captured_calls[2][-1]["content"]
    finally:
        if prev_db is None:
            fastapi_app.dependency_overrides.pop(get_db_session, None)
        else:
            fastapi_app.dependency_overrides[get_db_session] = prev_db
        if prev_user is None:
            fastapi_app.dependency_overrides.pop(get_current_user, None)
        else:
            fastapi_app.dependency_overrides[get_current_user] = prev_user
        await engine.dispose()
