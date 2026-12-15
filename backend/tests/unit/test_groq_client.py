"""Unit tests for the shared Groq LLM client helper."""
import logging
import httpx
import pytest

from app.ai import groq_client


class _FakeResponse:
    def __init__(self, status_code: int, json_data=None, text: str = ""):
        self.status_code = status_code
        self._json_data = json_data or {}
        self.text = text

    def json(self):
        return self._json_data


@pytest.mark.asyncio
async def test_groq_returns_none_when_key_missing(monkeypatch):
    monkeypatch.setattr(groq_client.settings, "GROQ_API_KEY", "")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    result = await groq_client.generate_groq_completion("hello")
    assert result is None


@pytest.mark.asyncio
async def test_groq_returns_completion_on_200(monkeypatch):
    monkeypatch.setattr(groq_client.settings, "GROQ_API_KEY", "gsk_test_key")
    monkeypatch.setattr(groq_client.settings, "GROQ_MODEL", "llama-3.1-8b-instant")

    async def fake_post(self, url, headers=None, json=None):
        assert headers["Authorization"] == "Bearer gsk_test_key"
        assert json["model"] == "llama-3.1-8b-instant"
        return _FakeResponse(
            200,
            {"choices": [{"message": {"content": "  Use quantifiable metrics.  "}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    result = await groq_client.generate_groq_completion("Give me resume tips")
    assert result == "Use quantifiable metrics."


@pytest.mark.asyncio
async def test_groq_logs_and_falls_back_on_401(monkeypatch, caplog):
    monkeypatch.setattr(groq_client.settings, "GROQ_API_KEY", "gsk_secret_bad_key")

    async def fake_post(self, url, headers=None, json=None):
        return _FakeResponse(
            401,
            text='{"error":{"message":"Invalid API Key","code":"invalid_api_key"}}',
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    with caplog.at_level(logging.WARNING, logger="job360"):
        result = await groq_client.generate_groq_completion("hello")

    assert result is None
    assert "HTTP 401" in caplog.text
    assert "gsk_secret_bad_key" not in caplog.text


@pytest.mark.asyncio
async def test_groq_logs_and_falls_back_on_network_error(monkeypatch, caplog):
    monkeypatch.setattr(groq_client.settings, "GROQ_API_KEY", "gsk_test_key")

    async def fake_post(self, url, headers=None, json=None):
        raise httpx.ConnectError("connection failed")

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    with caplog.at_level(logging.WARNING, logger="job360"):
        result = await groq_client.generate_groq_completion("hello")

    assert result is None
    assert "Groq API request failed" in caplog.text


@pytest.mark.asyncio
async def test_groq_supports_multi_turn_messages(monkeypatch):
    monkeypatch.setattr(groq_client.settings, "GROQ_API_KEY", "gsk_test_key")
    monkeypatch.setattr(groq_client.settings, "GROQ_MODEL", "openai/gpt-oss-20b")

    captured_payload = {}

    async def fake_post(self, url, headers=None, json=None):
        captured_payload.update(json)
        return _FakeResponse(
            200,
            {"choices": [{"message": {"content": "Shorter version ready."}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    turns = [
        {"role": "system", "content": "You are a career coach."},
        {"role": "user", "content": "Give 3 resume tips."},
        {"role": "assistant", "content": "1. Quantify impact..."},
        {"role": "user", "content": "Make that shorter."},
    ]
    result = await groq_client.generate_groq_completion(messages=turns)
    assert result == "Shorter version ready."
    assert captured_payload["messages"] == turns


@pytest.mark.asyncio
async def test_groq_stream_parses_sse_and_ignores_reasoning(monkeypatch):
    monkeypatch.setattr(groq_client.settings, "GROQ_API_KEY", "gsk_stream_key")
    monkeypatch.setattr(groq_client.settings, "GROQ_MODEL", "openai/gpt-oss-20b")

    sse_lines = [
        'data: {"choices":[{"delta":{"reasoning":"thinking..."}}]}',
        'data: {"choices":[{"delta":{"content":"Hello "}}]}',
        "",
        'data: {"choices":[{"delta":{"content":"world!"}}]}',
        "data: [DONE]",
    ]

    class _FakeStreamResp:
        status_code = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def aiter_lines(self):
            for ln in sse_lines:
                yield ln

    def fake_stream(self, method, url, headers=None, json=None):
        assert json["stream"] is True
        return _FakeStreamResp()

    monkeypatch.setattr(httpx.AsyncClient, "stream", fake_stream)

    collected = [chunk async for chunk in groq_client.stream_groq_completion("Hi")]
    assert collected == ["Hello ", "world!"]


@pytest.mark.asyncio
async def test_groq_fails_over_on_daily_tpd_429_and_404(monkeypatch):
    monkeypatch.setattr(groq_client.settings, "GROQ_API_KEY", "gsk_test_key")
    monkeypatch.setattr(groq_client.settings, "GROQ_MODEL", "openai/gpt-oss-20b")

    called_models = []
    seen_payloads = []

    async def fake_post(self, url, headers=None, json=None):
        called_models.append(json["model"])
        seen_payloads.append(json)
        if json["model"] == "openai/gpt-oss-20b":
            assert json.get("reasoning_effort") == "low"
            return _FakeResponse(
                429,
                text='{"error":{"message":"Rate limit reached on tokens per day (TPD): Limit 200000"}}',
            )
        if json["model"] == "qwen/qwen3.8-27b":
            assert "reasoning_effort" not in json
            return _FakeResponse(
                404,
                text='{"error":{"message":"model_not_found"}}',
            )
        return _FakeResponse(
            200,
            {"choices": [{"message": {"content": "Recovered via fallback model."}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    result = await groq_client.generate_groq_completion("Compare 8 LPA vs 6.5 LPA")
    assert result == "Recovered via fallback model."
    assert called_models == [
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
    ]


@pytest.mark.asyncio
async def test_groq_stream_fails_over_on_429_tpd_and_413(monkeypatch):
    monkeypatch.setattr(groq_client.settings, "GROQ_API_KEY", "gsk_stream_key")
    monkeypatch.setattr(groq_client.settings, "GROQ_MODEL", "openai/gpt-oss-20b")

    stream_models = []

    class _FakeStreamResp:
        def __init__(self, status_code: int, body: bytes = b"", lines=None):
            self.status_code = status_code
            self._body = body
            self._lines = lines or []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def aread(self):
            return self._body

        async def aiter_lines(self):
            for ln in self._lines:
                yield ln

    def fake_stream(self, method, url, headers=None, json=None):
        stream_models.append(json["model"])
        if json["model"] == "openai/gpt-oss-20b":
            return _FakeStreamResp(
                429,
                body=b'{"error":{"message":"tokens per day (TPD) limit reached"}}',
            )
        if json["model"] == "qwen/qwen3.8-27b":
            return _FakeStreamResp(413, body=b'{"error":{"message":"Request too large"}}')
        return _FakeStreamResp(
            200,
            lines=[
                'data: {"choices":[{"delta":{"content":"Product startup wins long-term."}}]}',
                "data: [DONE]",
            ],
        )

    monkeypatch.setattr(httpx.AsyncClient, "stream", fake_stream)

    collected = [chunk async for chunk in groq_client.stream_groq_completion("8 LPA vs 6.5 LPA")]
    assert collected == ["Product startup wins long-term."]
    assert stream_models == [
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
    ]


@pytest.mark.asyncio
async def test_groq_falls_back_to_real_openai_key_when_groq_missing(monkeypatch):
    monkeypatch.setattr(groq_client.settings, "GROQ_API_KEY", "")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(groq_client.settings, "OPENAI_API_KEY", "sk-real-test-key-123456")

    seen_urls = []

    async def fake_post(self, url, headers=None, json=None):
        seen_urls.append(url)
        assert headers["Authorization"] == "Bearer sk-real-test-key-123456"
        return _FakeResponse(
            200,
            {"choices": [{"message": {"content": "OpenAI fallback answer."}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    result = await groq_client.generate_groq_completion("Give me Python interview Q&A")
    assert result == "OpenAI fallback answer."
    assert seen_urls == [groq_client.OPENAI_CHAT_COMPLETIONS_URL]
