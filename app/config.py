"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv


ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)


@dataclass(frozen=True)
class Settings:
    """Immutable application configuration."""

    gemini_api_key: str
    gemini_model: str
    mongodb_uri: str
    mongodb_db_name: str
    app_title: str
    max_context_messages: int

    @classmethod
    def from_env(cls, *, reload_env: bool = False) -> "Settings":
        """Load settings from environment variables with sensible defaults."""
        if reload_env and ENV_PATH.is_file():
            load_dotenv(dotenv_path=ENV_PATH, override=True)

        raw_max_ctx = os.getenv("MAX_CONTEXT_MESSAGES", "40").strip()
        try:
            max_context_messages = max(2, int(raw_max_ctx))
        except ValueError:
            max_context_messages = 40

        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite",
            mongodb_uri=os.getenv("MONGODB_URI", "").strip(),
            mongodb_db_name=os.getenv("MONGODB_DB_NAME", "ai_chatbot").strip() or "ai_chatbot",
            app_title=os.getenv("APP_TITLE", "Gemini AI Chat").strip() or "Gemini AI Chat",
            max_context_messages=max_context_messages,
        )

    def validate_database(self) -> None:
        """Raise ValueError if MongoDB configuration is missing."""
        if not self.mongodb_uri:
            raise ValueError(
                "MONGODB_URI is not configured. Please set it in your .env file."
            )

    def validate_gemini(self) -> None:
        """Raise ValueError if Gemini API key is missing."""
        if not self.gemini_api_key:
            raise ValueError(
                "GEMINI_API_KEY is not configured. Please set it in your .env file."
            )


def get_settings(*, reload_env: bool = False) -> Settings:
    """Return current environment settings."""
    return Settings.from_env(reload_env=reload_env)
