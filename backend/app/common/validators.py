"""Shared security validators for file uploads and external URLs."""
from pathlib import Path
import re
from typing import Optional
from urllib.parse import urlparse

from fastapi import HTTPException, UploadFile, status

UPLOAD_ROOT = Path("uploads")
UPLOAD_CHUNK_BYTES = 64 * 1024  # 64 KB incremental read buffer
ALLOWED_AUDIO_EXTENSIONS = {".webm", ".wav", ".mp3", ".m4a", ".ogg", ".flac", ".mp4", ".mpeg", ".mpga"}


async def read_upload_bounded(
    file: UploadFile,
    max_bytes: int,
    label: str = "File",
) -> bytes:
    """Read an UploadFile incrementally and abort immediately if it exceeds max_bytes."""
    chunks: list[bytes] = []
    total = 0

    try:
        while True:
            chunk = await file.read(UPLOAD_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"{label} exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB).",
                )
            chunks.append(chunk)
        return b"".join(chunks)
    except TypeError:
        # Compatibility fallback for unit-test upload fakes whose async read() takes no size arg
        content = await file.read()
        if len(content) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"{label} exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB).",
            )
        return content


def sanitize_upload_filename(filename: Optional[str], default: str = "upload.bin") -> str:
    """Strip directory traversal, null bytes, and unsafe characters from an uploaded filename."""
    cleaned = (filename or "").replace("\x00", "").strip()
    base = Path(cleaned).name if cleaned else ""
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    if not safe:
        return default
    return safe[:180]


def validate_document_magic_bytes(ext: str, content: bytes) -> None:
    """Verify binary magic headers match the declared PDF or DOCX extension."""
    low_ext = (ext or "").lower()
    if low_ext == ".pdf":
        if not content.lstrip().startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PDF file header.",
            )
    elif low_ext == ".docx":
        if not content.startswith((b"PK\x03\x04", b"PK\x05\x06")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid DOCX archive header.",
            )


def validate_audio_upload(
    filename: Optional[str],
    content_type: Optional[str],
) -> str:
    """Validate audio extension and MIME type before STT forwarding."""
    safe_name = sanitize_upload_filename(filename, default="answer.webm")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported audio format. Upload WEBM, WAV, MP3, M4A, OGG, or FLAC.",
        )
    if content_type:
        ctype = content_type.split(";", 1)[0].strip().lower()
        if ctype and not (
            ctype.startswith("audio/")
            or ctype == "video/webm"
            or ctype == "application/octet-stream"
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid audio Content-Type.",
            )
    return safe_name


def validate_http_url(value: Optional[str]) -> Optional[str]:
    """Allow only empty/None or valid http(s) URLs to prevent javascript:/data: XSS injection."""
    if value is None:
        return None
    trimmed = value.strip()
    if not trimmed:
        return ""
    if any(ch in trimmed for ch in ("\x00", "\r", "\n")):
        raise ValueError("URL contains invalid control characters.")
    if trimmed.lower().startswith("www."):
        trimmed = f"https://{trimmed}"
    parsed = urlparse(trimmed)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must start with http:// or https:// and include a valid host.")
    return trimmed
