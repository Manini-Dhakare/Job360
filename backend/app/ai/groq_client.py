"""Shared free-tier Groq LLM client helper with safe config loading, streaming, and logging."""
import asyncio
import hashlib
import json
import os
import re
from typing import AsyncIterator, Dict, List, Optional

import httpx

from app.core.config import settings
from app.core.logging import logger
from app.core.redis import cache_get_json, cache_set_json

_SHARED_HTTP_CLIENT: Optional[httpx.AsyncClient] = None


def _is_usable_api_key(api_key: Optional[str]) -> bool:
    """Return True if the provided API key is non-empty and not a placeholder."""
    key = (api_key or "").strip()
    return bool(key) and not key.lower().startswith(("your_", "placeholder", "changeme", "replace_"))


def _get_http_client(timeout: float = 10.0) -> httpx.AsyncClient:
    """Return a shared pooled AsyncClient for Groq API keep-alive reuse."""
    global _SHARED_HTTP_CLIENT
    if _SHARED_HTTP_CLIENT is None or _SHARED_HTTP_CLIENT.is_closed:
        _SHARED_HTTP_CLIENT = httpx.AsyncClient(
            timeout=timeout,
            limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
        )
    return _SHARED_HTTP_CLIENT

GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_AUDIO_TRANSCRIPTIONS_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
OPENAI_CHAT_COMPLETIONS_URL = "https://api.openai.com/v1/chat/completions"
OPENAI_DEFAULT_MODEL = "gpt-4o-mini"
GROQ_WHISPER_MODEL = "whisper-large-v3-turbo"
FALLBACK_GROQ_MODELS = (
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-120b",
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
)
FALLBACK_GROQ_MODEL = FALLBACK_GROQ_MODELS[0]


def _is_usable_api_key(value: str) -> bool:
    """Return True only when an API key is set to a non-placeholder credential."""
    cleaned = (value or "").strip()
    if not cleaned:
        return False
    lowered = cleaned.lower()
    if lowered.startswith(("your_", "change_", "replace_", "example_")):
        return False
    if "placeholder" in lowered:
        return False
    return True


def _resolve_openai_key() -> str:
    raw = (getattr(settings, "OPENAI_API_KEY", "") or os.getenv("OPENAI_API_KEY", "")).strip()
    return raw if _is_usable_api_key(raw) else ""


def _resolve_retry_delay(resp: httpx.Response, default: float = 1.0) -> float:
    """Parse Retry-After header when present and clamp to a safe responsive bound."""
    raw = (resp.headers.get("retry-after") or "").strip() if hasattr(resp, "headers") else ""
    try:
        val = float(raw)
        if val > 0:
            return min(max(val, 0.5), 4.0)
    except ValueError:
        pass
    return default


def _build_model_candidates(primary_model: str) -> List[str]:
    """Try configured primary model first, then accessible free-tier fallback models."""
    candidates = [primary_model]
    for fallback in FALLBACK_GROQ_MODELS:
        if fallback not in candidates:
            candidates.append(fallback)
    return candidates


def _is_daily_limit_429(body_text: str) -> bool:
    """Detect daily TPD/RPD exhaustion where sleeping 1-2s on the same model cannot help."""
    lowered = (body_text or "").lower()
    return "per day" in lowered or "tpd" in lowered or "rpd" in lowered


def _build_chat_payload(
    model: str,
    chat_messages: List[Dict[str, str]],
    max_tokens: int,
    temperature: float,
    stream: bool = False,
) -> Dict[str, object]:
    """Build Groq chat completion payload with low reasoning effort on GPT-OSS models."""
    payload: Dict[str, object] = {
        "model": model,
        "messages": chat_messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if model.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = "low"
    if stream:
        payload["stream"] = True
    return payload


def _resolve_groq_credentials(
    prompt: Optional[str],
    messages: Optional[List[Dict[str, str]]],
) -> tuple[str, List[Dict[str, str]], str]:
    """Resolve API key, sanitized chat messages, and active model name."""
    api_key = (settings.GROQ_API_KEY or os.getenv("GROQ_API_KEY", "")).strip()
    chat_messages: List[Dict[str, str]] = []
    if messages:
        chat_messages = [
            {
                "role": m["role"],
                "content": re.sub(r"\n{3,}", "\n\n", m["content"].strip()),
            }
            for m in messages
            if m.get("role") in ("system", "user", "assistant") and m.get("content")
        ]
    elif prompt:
        chat_messages = [
            {"role": "user", "content": re.sub(r"\n{3,}", "\n\n", prompt.strip())}
        ]
    model = (settings.GROQ_MODEL or "openai/gpt-oss-20b").strip()
    return api_key, chat_messages, model


async def _generate_openai_completion(
    chat_messages: List[Dict[str, str]],
    max_tokens: int,
    temperature: float,
    timeout: float,
) -> Optional[str]:
    """Fallback to OpenAI Chat Completions when OPENAI_API_KEY is configured."""
    openai_key = _resolve_openai_key()
    if not openai_key or not chat_messages:
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                OPENAI_CHAT_COMPLETIONS_URL,
                headers={"Authorization": f"Bearer {openai_key}"},
                json={
                    "model": OPENAI_DEFAULT_MODEL,
                    "messages": chat_messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                },
            )
        if resp.status_code != 200:
            logger.warning("OpenAI fallback returned HTTP %s: %s", resp.status_code, resp.text[:300])
            return None
        choices = (resp.json() or {}).get("choices") or []
        if not choices:
            return None
        return ((choices[0].get("message") or {}).get("content") or "").strip() or None
    except Exception as exc:
        logger.warning("OpenAI fallback request failed: %s", exc)
        return None


async def _stream_openai_completion(
    chat_messages: List[Dict[str, str]],
    max_tokens: int,
    temperature: float,
    timeout: float,
) -> AsyncIterator[str]:
    """Stream SSE chunks from OpenAI Chat Completions when OPENAI_API_KEY is configured."""
    openai_key = _resolve_openai_key()
    if not openai_key or not chat_messages:
        return
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST",
                OPENAI_CHAT_COMPLETIONS_URL,
                headers={"Authorization": f"Bearer {openai_key}"},
                json={
                    "model": OPENAI_DEFAULT_MODEL,
                    "messages": chat_messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "stream": True,
                },
            ) as resp:
                if resp.status_code != 200:
                    body = await resp.aread()
                    logger.warning(
                        "OpenAI streaming fallback returned HTTP %s: %s",
                        resp.status_code,
                        body.decode("utf-8", errors="replace")[:300],
                    )
                    return
                async for line in resp.aiter_lines():
                    raw = line.strip()
                    if not raw or not raw.startswith("data:"):
                        continue
                    payload_str = raw[5:].strip()
                    if payload_str == "[DONE]":
                        break
                    try:
                        chunk_json = json.loads(payload_str)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk_json.get("choices") or []
                    if not choices:
                        continue
                    content = (choices[0].get("delta") or {}).get("content")
                    if content:
                        yield content
    except Exception as exc:
        logger.warning("OpenAI streaming fallback failed: %s", exc)


async def generate_groq_completion(
    prompt: Optional[str] = None,
    *,
    messages: Optional[List[Dict[str, str]]] = None,
    max_tokens: int = 280,
    temperature: float = 0.4,
    timeout: float = 10.0,
) -> Optional[str]:
    """Send a single-prompt or multi-turn chat completion request to Groq (with OpenAI fallback)."""
    api_key, chat_messages, primary_model = _resolve_groq_credentials(prompt, messages)
    if not chat_messages:
        return None
    if not api_key:
        return await _generate_openai_completion(chat_messages, max_tokens, temperature, timeout)

    cache_key: Optional[str] = None
    if temperature <= 0.35:
        raw_sig = json.dumps(
            {
                "m": primary_model,
                "msgs": chat_messages,
                "max": max_tokens,
                "t": round(temperature, 2),
            },
            sort_keys=True,
        )
        cache_key = f"llm:{hashlib.sha256(raw_sig.encode('utf-8')).hexdigest()}"
        cached = await cache_get_json(cache_key)
        if isinstance(cached, str) and cached:
            return cached

    client = _get_http_client(timeout)
    for active_model in _build_model_candidates(primary_model):
        for attempt in range(2):
            try:
                resp = await client.post(
                    GROQ_CHAT_COMPLETIONS_URL,
                    headers={"Authorization": f"Bearer {api_key}"},
                    json=_build_chat_payload(
                        active_model, chat_messages, max_tokens, temperature
                    ),
                    timeout=timeout,
                )
                if resp.status_code in (429, 500, 502, 503):
                    if attempt == 0 and not (
                        resp.status_code == 429 and _is_daily_limit_429(resp.text)
                    ):
                        await asyncio.sleep(_resolve_retry_delay(resp))
                        continue
                    logger.warning(
                        "Groq API (%s) returned HTTP %s; trying fallback if available.",
                        active_model,
                        resp.status_code,
                    )
                    break
                if resp.status_code in (400, 404, 413):
                    logger.warning(
                        "Groq API (%s) returned HTTP %s; trying fallback if available.",
                        active_model,
                        resp.status_code,
                    )
                    break
                if resp.status_code != 200:
                    logger.warning("Groq API returned HTTP %s: %s", resp.status_code, resp.text[:300])
                    return await _generate_openai_completion(
                        chat_messages, max_tokens, temperature, timeout
                    )

                data = resp.json()
                choices = data.get("choices") or []
                if not choices:
                    logger.warning("Groq API returned empty choices payload.")
                    break
                content = ((choices[0].get("message") or {}).get("content") or "").strip()
                if content:
                    if cache_key:
                        await cache_set_json(cache_key, content, ttl_seconds=1800)
                    return content
                break
            except Exception as exc:
                if attempt == 0:
                    await asyncio.sleep(0.5)
                    continue
                logger.warning("Groq API request failed: %s", exc)
                return await _generate_openai_completion(
                    chat_messages, max_tokens, temperature, timeout
                )
    return await _generate_openai_completion(chat_messages, max_tokens, temperature, timeout)


async def stream_groq_completion(
    prompt: Optional[str] = None,
    *,
    messages: Optional[List[Dict[str, str]]] = None,
    max_tokens: int = 2000,
    temperature: float = 0.4,
    timeout: float = 30.0,
) -> AsyncIterator[str]:
    """Stream text delta chunks from Groq's chat completions SSE endpoint (with OpenAI fallback)."""
    api_key, chat_messages, primary_model = _resolve_groq_credentials(prompt, messages)
    if not chat_messages:
        return
    if not api_key:
        async for chunk in _stream_openai_completion(
            chat_messages, max_tokens, temperature, timeout
        ):
            yield chunk
        return

    for active_model in _build_model_candidates(primary_model):
        for attempt in range(2):
            yielded = False
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    async with client.stream(
                        "POST",
                        GROQ_CHAT_COMPLETIONS_URL,
                        headers={"Authorization": f"Bearer {api_key}"},
                        json=_build_chat_payload(
                            active_model, chat_messages, max_tokens, temperature, stream=True
                        ),
                    ) as resp:
                        if resp.status_code in (429, 500, 502, 503):
                            body_text = ""
                            if resp.status_code == 429:
                                body_text = (await resp.aread()).decode("utf-8", errors="replace")
                            if attempt == 0 and not (
                                resp.status_code == 429 and _is_daily_limit_429(body_text)
                            ):
                                await asyncio.sleep(_resolve_retry_delay(resp))
                                continue
                            logger.warning(
                                "Groq streaming API (%s) returned HTTP %s; trying fallback if available.",
                                active_model,
                                resp.status_code,
                            )
                            break
                        if resp.status_code in (400, 404, 413):
                            logger.warning(
                                "Groq streaming API (%s) returned HTTP %s; trying fallback if available.",
                                active_model,
                                resp.status_code,
                            )
                            break
                        if resp.status_code != 200:
                            body = await resp.aread()
                            logger.warning(
                                "Groq streaming API returned HTTP %s: %s",
                                resp.status_code,
                                body.decode("utf-8", errors="replace")[:300],
                            )
                            async for chunk in _stream_openai_completion(
                                chat_messages, max_tokens, temperature, timeout
                            ):
                                yield chunk
                            return

                        async for line in resp.aiter_lines():
                            raw = line.strip()
                            if not raw or not raw.startswith("data:"):
                                continue
                            payload_str = raw[5:].strip()
                            if payload_str == "[DONE]":
                                break
                            try:
                                chunk_json = json.loads(payload_str)
                            except json.JSONDecodeError:
                                continue
                            choices = chunk_json.get("choices") or []
                            if not choices:
                                continue
                            delta = choices[0].get("delta") or {}
                            content = delta.get("content")
                            if content:
                                yielded = True
                                yield content
                        if yielded:
                            return
                        break
            except Exception as exc:
                if not yielded and attempt == 0:
                    await asyncio.sleep(0.5)
                    continue
                logger.warning("Groq streaming request failed: %s", exc)
                if not yielded:
                    async for chunk in _stream_openai_completion(
                        chat_messages, max_tokens, temperature, timeout
                    ):
                        yield chunk
                return
    async for chunk in _stream_openai_completion(chat_messages, max_tokens, temperature, timeout):
        yield chunk


async def transcribe_groq_audio(
    filename: str,
    content: bytes,
    *,
    content_type: Optional[str] = None,
    timeout: float = 30.0,
) -> Optional[str]:
    """Transcribe an uploaded audio file using Groq's free Whisper model."""
    api_key = (settings.GROQ_API_KEY or os.getenv("GROQ_API_KEY", "")).strip()
    if not api_key or not content:
        return None

    mime = content_type or "application/octet-stream"
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                GROQ_AUDIO_TRANSCRIPTIONS_URL,
                headers={"Authorization": f"Bearer {api_key}"},
                files={"file": (filename, content, mime)},
                data={"model": GROQ_WHISPER_MODEL},
            )
        if resp.status_code != 200:
            logger.warning(
                "Groq Whisper API returned HTTP %s: %s", resp.status_code, resp.text[:300]
            )
            return None

        text = (resp.json() or {}).get("text", "")
        return text.strip() or None
    except Exception as exc:
        logger.warning("Groq Whisper transcription failed: %s", exc)
        return None
