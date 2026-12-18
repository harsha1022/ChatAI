"""End-to-end Streamlit UI smoke tests using AppTest and mongomock."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import mongomock
from streamlit.testing.v1 import AppTest

from app.database import DatabaseManager


class _FakeDatabaseManager:
    def __init__(self, settings=None) -> None:
        self._client = mongomock.MongoClient()
        self._db = self._client["test_ui_chatbot"]
        DatabaseManager.ensure_indexes(self._db)

    def connect(self):
        return self._db


def test_auth_and_chat_ui_flow(monkeypatch) -> None:
    fake_db_manager = _FakeDatabaseManager()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("MONGODB_URI", "mongodb://localhost:27017")

    with (
        patch("app.database.DatabaseManager", return_value=fake_db_manager),
        patch(
            "app.gemini_service.GeminiService.stream_response",
            return_value=iter(["Hello ", "from Gemini!"]),
        ),
    ):
        app_path = str(Path(__file__).resolve().parents[1] / "app.py")
        at = AppTest.from_file(app_path, default_timeout=15)
        at.run()
        assert not at.exception

        # Register a new account via the Create Account tab
        register_tab = at.tabs[1]
        register_tab.text_input[0].input("alex_ui")
        register_tab.text_input[1].input("alex_ui@example.com")
        register_tab.text_input[2].input("Password123")
        register_tab.text_input[3].input("Password123")
        register_tab.button[0].click()
        at.run()
        assert not at.exception
        assert at.session_state["user"]["username"] == "alex_ui"

        # Send a chat message via chat_input
        at.chat_input[0].set_value("Hi Gemini!").run()
        assert not at.exception
        assert len(at.chat_message) >= 2

        # Verify conversation and messages were persisted in MongoDB
        conv_id = at.session_state["active_conversation_id"]
        assert conv_id is not None

        db = fake_db_manager.connect()
        messages = list(db.messages.find({"conversation_id": conv_id}))
        assert len(messages) == 2
        assert messages[0]["content"] == "Hi Gemini!"
        assert messages[1]["content"] == "Hello from Gemini!"
