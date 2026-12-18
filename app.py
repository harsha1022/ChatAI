"""Streamlit entry point for the AI Chatbot application."""

from __future__ import annotations

import os

import streamlit as st

from app.auth import AuthService, get_current_user
from app.chat_service import ChatService
from app.config import Settings, get_settings
from app.database import DatabaseError, DatabaseManager
from app.gemini_service import GeminiService
from app.ui import apply_theme_styles, render_auth_view, render_chat_view


@st.cache_resource
def _get_database_manager(mongodb_uri: str, mongodb_db_name: str) -> DatabaseManager:
    """Create and cache a DatabaseManager keyed by MongoDB connection settings."""
    settings = get_settings()
    if settings.mongodb_uri != mongodb_uri or settings.mongodb_db_name != mongodb_db_name:
        settings = Settings(
            gemini_api_key=settings.gemini_api_key,
            gemini_model=settings.gemini_model,
            mongodb_uri=mongodb_uri,
            mongodb_db_name=mongodb_db_name,
            app_title=settings.app_title,
            max_context_messages=settings.max_context_messages,
        )
    return DatabaseManager(settings)


def main() -> None:
    """Configure page, connect to MongoDB, and route between auth and chat views."""
    is_test = bool(os.getenv("PYTEST_CURRENT_TEST"))
    settings = get_settings(reload_env=not is_test)

    st.set_page_config(
        page_title=settings.app_title,
        page_icon="💬",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    if "theme" not in st.session_state:
        st.session_state["theme"] = "dark"

    apply_theme_styles(st.session_state["theme"])

    try:
        manager = _get_database_manager(settings.mongodb_uri, settings.mongodb_db_name)
        db = manager.connect()
    except DatabaseError as exc:
        _get_database_manager.clear()
        st.error(f"Database Connection Error: {exc}")
        st.info("Check that your `.env` file has a valid `MONGODB_URI` and MongoDB is reachable.")
        return

    auth_service = AuthService(db)
    chat_service = ChatService(db)
    gemini_service = GeminiService(settings=settings)

    if get_current_user(st.session_state) is None:
        render_auth_view(auth_service, settings)
    else:
        render_chat_view(chat_service, gemini_service, settings)


if __name__ == "__main__":
    main()
