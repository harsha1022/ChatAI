"""User authentication, input validation, bcrypt password hashing, and session helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping, MutableMapping, Optional

import bcrypt
from bson import ObjectId
from bson.errors import InvalidId
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError


USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class AuthError(Exception):
    """Base exception for authentication and validation failures."""


class ValidationError(AuthError):
    """Raised when user input fails validation."""


@dataclass(frozen=True)
class UserAccount:
    """Public representation of an authenticated user (never includes password hash)."""

    id: str
    username: str
    email: str
    created_at: datetime


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def validate_username(username: str) -> str:
    """Validate and normalize a username."""
    cleaned = (username or "").strip()
    if not USERNAME_PATTERN.match(cleaned):
        raise ValidationError(
            "Username must be 3-30 characters and contain only letters, numbers, '.', '_', or '-'."
        )
    return cleaned


def validate_email(email: str) -> str:
    """Validate and normalize an email address."""
    cleaned = (email or "").strip()
    if len(cleaned) > 254 or not EMAIL_PATTERN.match(cleaned):
        raise ValidationError("Please enter a valid email address.")
    return cleaned


def validate_password(password: str) -> None:
    """Validate password complexity and bcrypt length limits."""
    if not password or len(password) < 8:
        raise ValidationError("Password must be at least 8 characters long.")
    if len(password.encode("utf-8")) > 72:
        raise ValidationError("Password must not exceed 72 bytes.")
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        raise ValidationError("Password must contain at least one letter and one number.")


class AuthService:
    """Handles user registration and login backed by MongoDB."""

    def __init__(self, db: Database) -> None:
        self._users = db.users

    def register_user(
        self,
        username: str,
        email: str,
        password: str,
        confirm_password: str,
    ) -> UserAccount:
        """Create a new user account with a bcrypt-hashed password."""
        clean_username = validate_username(username)
        clean_email = validate_email(email)
        validate_password(password)

        if password != confirm_password:
            raise ValidationError("Passwords do not match.")

        username_lower = clean_username.lower()
        email_lower = clean_email.lower()

        if self._users.find_one({"username_lower": username_lower}):
            raise AuthError("That username is already taken.")
        if self._users.find_one({"email_lower": email_lower}):
            raise AuthError("An account with that email already exists.")

        now = datetime.now(timezone.utc)
        doc = {
            "username": clean_username,
            "username_lower": username_lower,
            "email": clean_email,
            "email_lower": email_lower,
            "password_hash": hash_password(password),
            "created_at": now,
        }

        try:
            result = self._users.insert_one(doc)
        except DuplicateKeyError as exc:
            raise AuthError("Username or email is already registered.") from exc

        return UserAccount(
            id=str(result.inserted_id),
            username=clean_username,
            email=clean_email,
            created_at=now,
        )

    def authenticate_user(self, identifier: str, password: str) -> UserAccount:
        """Authenticate a user by username or email and verify password."""
        clean_identifier = (identifier or "").strip().lower()
        if not clean_identifier or not password:
            raise ValidationError("Please enter both your username/email and password.")

        user_doc = self._users.find_one(
            {
                "$or": [
                    {"username_lower": clean_identifier},
                    {"email_lower": clean_identifier},
                ]
            }
        )
        if not user_doc or not verify_password(password, user_doc.get("password_hash", "")):
            raise AuthError("Invalid username/email or password.")

        return UserAccount(
            id=str(user_doc["_id"]),
            username=user_doc["username"],
            email=user_doc["email"],
            created_at=user_doc["created_at"],
        )

    def get_user_by_id(self, user_id: str) -> Optional[UserAccount]:
        """Look up a user by string ObjectId."""
        try:
            oid = ObjectId(user_id)
        except (InvalidId, TypeError):
            return None

        user_doc = self._users.find_one({"_id": oid})
        if not user_doc:
            return None

        return UserAccount(
            id=str(user_doc["_id"]),
            username=user_doc["username"],
            email=user_doc["email"],
            created_at=user_doc["created_at"],
        )


def login_session(session_state: MutableMapping[str, Any], user: UserAccount) -> None:
    """Store authenticated user info in session state and reset active chat selection."""
    session_state["user"] = {
        "id": user.id,
        "username": user.username,
        "email": user.email,
    }
    session_state["active_conversation_id"] = None


def logout_session(session_state: MutableMapping[str, Any]) -> None:
    """Clear user authentication and conversation state from session state."""
    for key in ("user", "active_conversation_id", "pending_prompt", "renaming_conv_id"):
        session_state.pop(key, None)


def get_current_user(session_state: Mapping[str, Any]) -> Optional[dict[str, str]]:
    """Return the active session user dict, or None if unauthenticated."""
    user = session_state.get("user")
    if isinstance(user, dict) and user.get("id") and user.get("username"):
        return user
    return None
