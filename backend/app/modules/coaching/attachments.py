"""Attachment parsing helpers for Career Copilot (PDF, DOCX, TXT/MD, and Audio)."""
import asyncio
import io
import zipfile
from pathlib import Path
from typing import Any, Dict

import fitz  # PyMuPDF
import ftfy
from docx import Document
from fastapi import HTTPException, UploadFile, status

from app.ai.groq_client import transcribe_groq_audio
from app.common.validators import (
    read_upload_bounded,
    sanitize_upload_filename,
    validate_document_magic_bytes,
)

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_EXTRACTED_CHARS = 6000
MAX_PDF_PAGES = 25
MAX_DOCX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024
MAX_DOCX_ARCHIVE_ENTRIES = 200

DOC_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".webm", ".ogg", ".flac"}


def _validate_docx_bytes(content: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_DOCX_ARCHIVE_ENTRIES:
            raise ValueError("Too many archive entries")
        if sum(max(0, i.file_size) for i in infos) > MAX_DOCX_UNCOMPRESSED_BYTES:
            raise ValueError("Archive uncompressed size limit exceeded")


def _extract_docx_text(content: bytes) -> str:
    """Extract text from both paragraphs and tables in a DOCX file."""
    _validate_docx_bytes(content)
    doc = Document(io.BytesIO(content))
    parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            row_cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))
    return "\n".join(parts).strip()


def _extract_pdf_text(content: bytes) -> str:
    """Extract bounded text from a text-based PDF."""
    pages = []
    char_count = 0
    with fitz.open(stream=content, filetype="pdf") as doc:
        for p_idx, page in enumerate(doc):
            if p_idx >= MAX_PDF_PAGES or char_count >= MAX_EXTRACTED_CHARS * 2:
                break
            txt = page.get_text("text", flags=fitz.TEXTFLAGS_SEARCH)
            pages.append(txt)
            char_count += len(txt)
    return "\n".join(pages).strip()


def _decode_plain_text(content: bytes) -> str:
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return content.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace").strip()


async def parse_coaching_attachment(file: UploadFile) -> Dict[str, Any]:
    """Validate and extract bounded text from an uploaded document or audio file."""
    filename = sanitize_upload_filename(file.filename, default="attachment")
    ext = Path(filename).suffix.lower()

    if ext not in DOC_EXTENSIONS and ext not in AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Upload PDF, DOCX, TXT, MD, or audio (MP3, WAV, M4A, WEBM).",
        )

    content = await read_upload_bounded(file, MAX_ATTACHMENT_BYTES, label="Attachment")
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if ext in AUDIO_EXTENSIONS:
        transcript = await transcribe_groq_audio(
            filename, content, content_type=file.content_type
        )
        if not transcript:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Could not transcribe audio. Ensure GROQ_API_KEY is configured and audio contains clear speech.",
            )
        extracted = ftfy.fix_text(transcript).strip()
        file_type = "audio"
    else:
        if ext in (".pdf", ".docx"):
            validate_document_magic_bytes(ext, content)
        try:
            if ext == ".pdf":
                raw = await asyncio.to_thread(_extract_pdf_text, content)
            elif ext == ".docx":
                raw = await asyncio.to_thread(_extract_docx_text, content)
            else:
                raw = _decode_plain_text(content)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Failed to read {ext.upper()} file.",
            ) from exc

        extracted = ftfy.fix_text(raw).strip()
        if not extracted:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No readable text found in this document. Please upload a text-based PDF, DOCX, or TXT file.",
            )
        file_type = ext.lstrip(".")

    clipped = extracted[:MAX_EXTRACTED_CHARS]
    if len(extracted) > MAX_EXTRACTED_CHARS:
        clipped += "\n...[truncated]"

    preview = " ".join(clipped.split())[:140]
    return {
        "filename": filename,
        "file_type": file_type,
        "char_count": len(clipped),
        "preview": preview,
        "extracted_text": clipped,
    }
