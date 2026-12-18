"""Google Gemini API integration using the official google-genai SDK."""

from __future__ import annotations

from typing import Iterator, Optional, Sequence

from google import genai
from google.genai import types
from google.genai.errors import APIError

from app.chat_service import ChatMessage
from app.config import Settings, get_settings


DEFAULT_SYSTEM_INSTRUCTION = (
    "You are a helpful, accurate, and concise AI assistant. "
    "Format code blocks with appropriate language tags and keep explanations clear."
)


class GeminiServiceError(Exception):
    """Raised when a Gemini API call fails or is misconfigured."""


class GeminiService:
    """Wrapper around the Google Gemini SDK supporting multi-turn conversation context."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[genai.Client] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._client = client

    def _get_client(self) -> genai.Client:
        if self._client is not None:
            return self._client

        try:
            self._settings.validate_gemini()
        except ValueError as exc:
            raise GeminiServiceError(str(exc)) from exc

        self._client = genai.Client(api_key=self._settings.gemini_api_key)
        return self._client

    @staticmethod
    def build_history(messages: Sequence[ChatMessage]) -> list[types.Content]:
        """Convert persisted ChatMessage items into Gemini Content history objects."""
        history: list[types.Content] = []
        for msg in messages:
            content = (msg.content or "").strip()
            if not content:
                continue
            gemini_role = "user" if msg.role == "user" else "model"
            history.append(
                types.Content(
                    role=gemini_role,
                    parts=[types.Part.from_text(text=content)],
                )
            )
        return history

    def _sanitize_error_message(self, message: str) -> str:
        """Ensure API keys are never leaked in error messages."""
        api_key = self._settings.gemini_api_key
        if api_key and api_key in message:
            return message.replace(api_key, "[REDACTED]")
        return message

    def _translate_api_error(self, exc: APIError) -> str:
        code = getattr(exc, "code", None)
        detail = self._sanitize_error_message(getattr(exc, "message", "") or "").strip()
        if code in (401, 403):
            return "Gemini API authentication failed. Please verify GEMINI_API_KEY in .env."
        if code == 404:
            return (
                f"Gemini model '{self._settings.gemini_model}' is unavailable or not found. "
                "Update GEMINI_MODEL in .env (for example, gemini-3.5-flash-lite)."
            )
        if code == 429:
            return "Gemini API rate limit reached. Please wait a moment and try again."
        if code == 400:
            return (
                f"Gemini rejected the request: {detail}"
                if detail
                else "The request could not be processed by Gemini. Please check your input or model setting."
            )
        if code and int(code) >= 500:
            return "Gemini service is temporarily unavailable. Please try again shortly."
        if detail:
            return f"Gemini API error ({code}): {detail}" if code else f"Gemini API error: {detail}"
        return "Gemini API error occurred. Please try again."

    def stream_response(
        self,
        history_messages: Sequence[ChatMessage],
        user_prompt: str,
    ) -> Iterator[str]:
        """Stream a Gemini response given prior conversation messages and a new user prompt."""
        clean_prompt = (user_prompt or "").strip()
        if not clean_prompt:
            raise GeminiServiceError("Prompt cannot be empty.")

        client = self._get_client()
        history = self.build_history(history_messages)

        try:
            chat = client.chats.create(
                model=self._settings.gemini_model,
                history=history,
                config=types.GenerateContentConfig(
                    system_instruction=DEFAULT_SYSTEM_INSTRUCTION,
                ),
            )
            stream = chat.send_message_stream(clean_prompt)

            received_text = False
            for chunk in stream:
                text = getattr(chunk, "text", None)
                if text:
                    received_text = True
                    yield text

            if not received_text:
                raise GeminiServiceError(
                    "Gemini did not return any text for this prompt. Please try rephrasing."
                )
        except GeminiServiceError:
            raise
        except APIError as exc:
            raise GeminiServiceError(self._translate_api_error(exc)) from exc
        except Exception as exc:
            safe_msg = self._sanitize_error_message(str(exc))
            raise GeminiServiceError(
                f"Failed to generate response: {safe_msg}" if safe_msg else "Failed to generate response."
            ) from exc

    def generate_response(
        self,
        history_messages: Sequence[ChatMessage],
        user_prompt: str,
    ) -> str:
        """Return the complete Gemini response as a single string."""
        return "".join(self.stream_response(history_messages, user_prompt))
