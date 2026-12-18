"""Tests for Gemini API service, context passing, and error handling."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from google.genai.errors import APIError

from app.chat_service import ChatMessage
from app.config import Settings
from app.gemini_service import GeminiService, GeminiServiceError


def _make_settings(api_key: str = "test-secret-key") -> Settings:
    return Settings(
        gemini_api_key=api_key,
        gemini_model="gemini-3.5-flash-lite",
        mongodb_uri="mongodb://localhost:27017",
        mongodb_db_name="test_db",
        app_title="Gemini AI Chat",
        max_context_messages=20,
    )


def _sample_history() -> list[ChatMessage]:
    now = datetime.now(timezone.utc)
    return [
        ChatMessage("1", "c1", "u1", "user", "My name is Alex.", now),
        ChatMessage("2", "c1", "u1", "assistant", "Nice to meet you, Alex!", now),
    ]


class _FakeChats:
    def __init__(self, chunks: list[str] | None = None, error: Exception | None = None) -> None:
        self.created_calls: list[dict] = []
        self.sent_messages: list[str] = []
        self._chunks = chunks if chunks is not None else ["Hello ", "Alex!"]
        self._error = error

    def create(self, **kwargs):
        self.created_calls.append(kwargs)
        outer = self

        class _FakeChat:
            def send_message_stream(self, prompt: str):
                outer.sent_messages.append(prompt)
                if outer._error is not None:
                    raise outer._error
                for text in outer._chunks:
                    yield SimpleNamespace(text=text)

        return _FakeChat()


class _FakeClient:
    def __init__(self, chunks: list[str] | None = None, error: Exception | None = None) -> None:
        self.chats = _FakeChats(chunks=chunks, error=error)


def test_build_history_maps_roles() -> None:
    history = GeminiService.build_history(_sample_history())
    assert len(history) == 2
    assert history[0].role == "user"
    assert history[0].parts[0].text == "My name is Alex."
    assert history[1].role == "model"
    assert history[1].parts[0].text == "Nice to meet you, Alex!"


def test_generate_response_preserves_conversation_context() -> None:
    fake_client = _FakeClient(chunks=["Your name is ", "Alex."])
    service = GeminiService(settings=_make_settings(), client=fake_client)

    reply = service.generate_response(_sample_history(), "What is my name?")

    assert reply == "Your name is Alex."
    assert len(fake_client.chats.created_calls) == 1
    call_kwargs = fake_client.chats.created_calls[0]
    assert call_kwargs["model"] == "gemini-3.5-flash-lite"
    assert len(call_kwargs["history"]) == 2
    assert fake_client.chats.sent_messages == ["What is my name?"]


def test_missing_api_key_raises_clean_error() -> None:
    service = GeminiService(settings=_make_settings(api_key=""))
    with pytest.raises(GeminiServiceError, match="GEMINI_API_KEY is not configured"):
        service.generate_response([], "Hello")


def test_empty_prompt_and_empty_stream_handled() -> None:
    fake_client = _FakeClient(chunks=[""])
    service = GeminiService(settings=_make_settings(), client=fake_client)

    with pytest.raises(GeminiServiceError, match="Prompt cannot be empty"):
        service.generate_response([], "   ")

    with pytest.raises(GeminiServiceError, match="did not return any text"):
        service.generate_response([], "Hello")


def test_api_error_and_secret_redaction() -> None:
    rate_limit_err = APIError(code=429, response_json={"error": {"message": "Quota exceeded"}})
    service_rate = GeminiService(
        settings=_make_settings(),
        client=_FakeClient(error=rate_limit_err),
    )
    with pytest.raises(GeminiServiceError, match="rate limit"):
        service_rate.generate_response([], "Hello")

    not_found_err = APIError(code=404, response_json={"error": {"message": "Model not found"}})
    service_not_found = GeminiService(
        settings=_make_settings(),
        client=_FakeClient(error=not_found_err),
    )
    with pytest.raises(GeminiServiceError, match="unavailable or not found"):
        service_not_found.generate_response([], "Hello")

    leaked_err = RuntimeError("Connection failed for key test-secret-key")
    service_leak = GeminiService(
        settings=_make_settings(api_key="test-secret-key"),
        client=_FakeClient(error=leaked_err),
    )
    with pytest.raises(GeminiServiceError) as exc_info:
        service_leak.generate_response([], "Hello")

    assert "test-secret-key" not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)
