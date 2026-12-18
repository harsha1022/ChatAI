"""Tests for chat persistence, history retrieval, rename/delete, and user isolation."""

from __future__ import annotations

import mongomock
import pytest

from app.chat_service import (
    DEFAULT_CHAT_TITLE,
    ChatNotFoundError,
    ChatService,
    ChatValidationError,
)
from app.database import DatabaseManager


@pytest.fixture()
def chat_service() -> ChatService:
    client = mongomock.MongoClient()
    db = client["test_chatbot"]
    DatabaseManager.ensure_indexes(db)
    return ChatService(db)


def test_create_list_rename_and_delete_conversation(chat_service: ChatService) -> None:
    conv = chat_service.create_conversation("user_1")
    assert conv.title == DEFAULT_CHAT_TITLE

    renamed = chat_service.rename_conversation(conv.id, "user_1", "  Python   Tips  ")
    assert renamed.title == "Python Tips"

    conversations = chat_service.list_conversations("user_1")
    assert len(conversations) == 1
    assert conversations[0].title == "Python Tips"

    assert chat_service.delete_conversation(conv.id, "user_1") is True
    assert chat_service.list_conversations("user_1") == []


def test_auto_title_and_history_restoration(chat_service: ChatService) -> None:
    conv = chat_service.create_conversation("user_1")
    chat_service.add_message(
        conv.id,
        "user_1",
        "user",
        "How do I design a scalable MongoDB schema for chat history?",
    )
    chat_service.add_message(
        conv.id,
        "user_1",
        "assistant",
        "Store conversations and messages in separate collections indexed by user_id.",
    )
    chat_service.add_message(conv.id, "user_1", "user", "Give me an index example.")

    restored_conv = chat_service.get_conversation(conv.id, "user_1")
    assert restored_conv.title.startswith("How do I design a scalable MongoDB")

    all_messages = chat_service.get_messages(conv.id, "user_1")
    assert [m.role for m in all_messages] == ["user", "assistant", "user"]
    assert all_messages[0].content.startswith("How do I design")
    assert all_messages[2].content == "Give me an index example."

    recent_two = chat_service.get_messages(conv.id, "user_1", limit=2)
    assert len(recent_two) == 2
    assert recent_two[0].role == "assistant"
    assert recent_two[1].content == "Give me an index example."


def test_user_data_isolation(chat_service: ChatService) -> None:
    conv_a = chat_service.create_conversation("user_a", "Secret Notes")
    chat_service.add_message(conv_a.id, "user_a", "user", "Private prompt")

    assert chat_service.list_conversations("user_b") == []

    with pytest.raises(ChatNotFoundError):
        chat_service.get_conversation(conv_a.id, "user_b")

    with pytest.raises(ChatNotFoundError):
        chat_service.get_messages(conv_a.id, "user_b")

    with pytest.raises(ChatNotFoundError):
        chat_service.add_message(conv_a.id, "user_b", "user", "Injected message")

    with pytest.raises(ChatNotFoundError):
        chat_service.rename_conversation(conv_a.id, "user_b", "Hijacked")

    with pytest.raises(ChatNotFoundError):
        chat_service.delete_conversation(conv_a.id, "user_b")

    # Original data remains untouched
    assert len(chat_service.get_messages(conv_a.id, "user_a")) == 1


def test_message_and_title_validation(chat_service: ChatService) -> None:
    conv = chat_service.create_conversation("user_1")

    with pytest.raises(ChatValidationError):
        chat_service.rename_conversation(conv.id, "user_1", "   ")

    with pytest.raises(ChatValidationError):
        chat_service.add_message(conv.id, "user_1", "system", "Bad role")

    with pytest.raises(ChatValidationError):
        chat_service.add_message(conv.id, "user_1", "user", "   ")
