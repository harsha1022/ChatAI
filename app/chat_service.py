"""Conversation and message persistence with strict user-level isolation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database


DEFAULT_CHAT_TITLE = "New Chat"
MAX_TITLE_LENGTH = 100
MAX_MESSAGE_LENGTH = 32000


class ChatError(Exception):
    """Base exception for chat management errors."""


class ChatNotFoundError(ChatError):
    """Raised when a conversation does not exist or does not belong to the user."""


class ChatValidationError(ChatError):
    """Raised when conversation or message input is invalid."""


@dataclass(frozen=True)
class Conversation:
    """Represents a user-owned chat conversation."""

    id: str
    user_id: str
    title: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ChatMessage:
    """Represents a single user or assistant message in a conversation."""

    id: str
    conversation_id: str
    user_id: str
    role: str
    content: str
    created_at: datetime


def _parse_object_id(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError) as exc:
        raise ChatNotFoundError("Conversation not found.") from exc


def sanitize_title(title: str) -> str:
    """Normalize and validate a conversation title."""
    cleaned = " ".join((title or "").split())
    if not cleaned:
        raise ChatValidationError("Conversation title cannot be empty.")
    return cleaned[:MAX_TITLE_LENGTH]


def build_auto_title(message_text: str, max_len: int = 45) -> str:
    """Generate a concise conversation title from the first user prompt."""
    single_line = " ".join((message_text or "").split())
    if not single_line:
        return DEFAULT_CHAT_TITLE
    if len(single_line) <= max_len:
        return single_line
    return single_line[: max_len - 3].rstrip() + "..."


class ChatService:
    """CRUD operations for conversations and messages scoped to a specific user."""

    def __init__(self, db: Database) -> None:
        self._conversations = db.conversations
        self._messages = db.messages

    @staticmethod
    def _to_conversation(doc: dict) -> Conversation:
        return Conversation(
            id=str(doc["_id"]),
            user_id=doc["user_id"],
            title=doc["title"],
            created_at=doc["created_at"],
            updated_at=doc["updated_at"],
        )

    @staticmethod
    def _to_message(doc: dict) -> ChatMessage:
        return ChatMessage(
            id=str(doc["_id"]),
            conversation_id=doc["conversation_id"],
            user_id=doc["user_id"],
            role=doc["role"],
            content=doc["content"],
            created_at=doc["created_at"],
        )

    def create_conversation(self, user_id: str, title: str = DEFAULT_CHAT_TITLE) -> Conversation:
        """Create a new conversation owned by user_id."""
        if not user_id:
            raise ChatValidationError("User ID is required.")
        clean_title = sanitize_title(title) if title.strip() else DEFAULT_CHAT_TITLE
        now = datetime.now(timezone.utc)
        doc = {
            "user_id": user_id,
            "title": clean_title,
            "created_at": now,
            "updated_at": now,
        }
        result = self._conversations.insert_one(doc)
        doc["_id"] = result.inserted_id
        return self._to_conversation(doc)

    def list_conversations(self, user_id: str) -> list[Conversation]:
        """Return all conversations owned by user_id ordered by most recently updated."""
        if not user_id:
            return []
        cursor = self._conversations.find({"user_id": user_id}).sort("updated_at", DESCENDING)
        return [self._to_conversation(doc) for doc in cursor]

    def get_conversation(self, conversation_id: str, user_id: str) -> Conversation:
        """Fetch a single conversation if owned by user_id."""
        oid = _parse_object_id(conversation_id)
        doc = self._conversations.find_one({"_id": oid, "user_id": user_id})
        if not doc:
            raise ChatNotFoundError("Conversation not found.")
        return self._to_conversation(doc)

    def rename_conversation(
        self, conversation_id: str, user_id: str, new_title: str
    ) -> Conversation:
        """Rename a conversation owned by user_id."""
        clean_title = sanitize_title(new_title)
        oid = _parse_object_id(conversation_id)
        now = datetime.now(timezone.utc)

        result = self._conversations.update_one(
            {"_id": oid, "user_id": user_id},
            {"$set": {"title": clean_title, "updated_at": now}},
        )
        if result.matched_count == 0:
            raise ChatNotFoundError("Conversation not found.")

        return self.get_conversation(conversation_id, user_id)

    def delete_conversation(self, conversation_id: str, user_id: str) -> bool:
        """Delete a conversation and all its messages if owned by user_id."""
        oid = _parse_object_id(conversation_id)
        result = self._conversations.delete_one({"_id": oid, "user_id": user_id})
        if result.deleted_count == 0:
            raise ChatNotFoundError("Conversation not found.")

        self._messages.delete_many(
            {"conversation_id": conversation_id, "user_id": user_id}
        )
        return True

    def get_messages(
        self,
        conversation_id: str,
        user_id: str,
        limit: Optional[int] = None,
    ) -> list[ChatMessage]:
        """Return messages for a user-owned conversation in chronological order."""
        self.get_conversation(conversation_id, user_id)
        query = {"conversation_id": conversation_id, "user_id": user_id}

        if limit is not None and limit > 0:
            docs = list(
                self._messages.find(query)
                .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
                .limit(limit)
            )
            docs.reverse()
        else:
            docs = list(
                self._messages.find(query).sort(
                    [("created_at", ASCENDING), ("_id", ASCENDING)]
                )
            )

        return [self._to_message(doc) for doc in docs]

    def add_message(
        self,
        conversation_id: str,
        user_id: str,
        role: str,
        content: str,
    ) -> ChatMessage:
        """Append a message to a user-owned conversation and update its metadata."""
        if role not in ("user", "assistant"):
            raise ChatValidationError("Message role must be 'user' or 'assistant'.")

        clean_content = (content or "").strip()
        if not clean_content:
            raise ChatValidationError("Message cannot be empty.")
        if len(clean_content) > MAX_MESSAGE_LENGTH:
            raise ChatValidationError(
                f"Message exceeds maximum length of {MAX_MESSAGE_LENGTH} characters."
            )

        conv = self.get_conversation(conversation_id, user_id)
        oid = ObjectId(conv.id)
        now = datetime.now(timezone.utc)

        msg_doc = {
            "conversation_id": conv.id,
            "user_id": user_id,
            "role": role,
            "content": clean_content,
            "created_at": now,
        }
        result = self._messages.insert_one(msg_doc)
        msg_doc["_id"] = result.inserted_id

        update_fields: dict = {"updated_at": now}
        if role == "user" and conv.title == DEFAULT_CHAT_TITLE:
            update_fields["title"] = build_auto_title(clean_content)

        self._conversations.update_one(
            {"_id": oid, "user_id": user_id},
            {"$set": update_fields},
        )
        return self._to_message(msg_doc)
