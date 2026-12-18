"""Tests for user authentication, bcrypt password hashing, validation, and sessions."""

from __future__ import annotations

import mongomock
import pytest

from app.auth import (
    AuthError,
    AuthService,
    ValidationError,
    get_current_user,
    hash_password,
    login_session,
    logout_session,
    verify_password,
)
from app.database import DatabaseManager


@pytest.fixture()
def auth_service() -> AuthService:
    client = mongomock.MongoClient()
    db = client["test_chatbot"]
    DatabaseManager.ensure_indexes(db)
    return AuthService(db)


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("SecurePass123")
    assert hashed != "SecurePass123"
    assert verify_password("SecurePass123", hashed) is True
    assert verify_password("WrongPass123", hashed) is False
    assert verify_password("SecurePass123", "not-a-valid-hash") is False


def test_register_and_authenticate_by_username_and_email(auth_service: AuthService) -> None:
    user = auth_service.register_user(
        username="Alice_Dev",
        email="Alice@Example.com",
        password="Password123",
        confirm_password="Password123",
    )

    assert user.username == "Alice_Dev"
    assert user.email == "Alice@Example.com"

    by_username = auth_service.authenticate_user("alice_dev", "Password123")
    assert by_username.id == user.id

    by_email = auth_service.authenticate_user("ALICE@example.com", "Password123")
    assert by_email.id == user.id


def test_duplicate_registration_rejected(auth_service: AuthService) -> None:
    auth_service.register_user("bob_user", "bob@example.com", "Password123", "Password123")

    with pytest.raises(AuthError, match="username"):
        auth_service.register_user("BOB_USER", "other@example.com", "Password123", "Password123")

    with pytest.raises(AuthError, match="email"):
        auth_service.register_user("other_user", "BOB@example.com", "Password123", "Password123")


def test_registration_validation_rules(auth_service: AuthService) -> None:
    with pytest.raises(ValidationError):
        auth_service.register_user("ab", "user@example.com", "Password123", "Password123")

    with pytest.raises(ValidationError):
        auth_service.register_user("valid_user", "not-an-email", "Password123", "Password123")

    with pytest.raises(ValidationError):
        auth_service.register_user("valid_user", "user@example.com", "short1", "short1")

    with pytest.raises(ValidationError):
        auth_service.register_user("valid_user", "user@example.com", "onlyletters", "onlyletters")

    with pytest.raises(ValidationError, match="do not match"):
        auth_service.register_user("valid_user", "user@example.com", "Password123", "Password456")


def test_invalid_login_rejected(auth_service: AuthService) -> None:
    auth_service.register_user("charlie", "charlie@example.com", "Password123", "Password123")

    with pytest.raises(AuthError, match="Invalid username/email or password"):
        auth_service.authenticate_user("charlie", "WrongPassword1")

    with pytest.raises(AuthError, match="Invalid username/email or password"):
        auth_service.authenticate_user("unknown_user", "Password123")


def test_session_lifecycle(auth_service: AuthService) -> None:
    user = auth_service.register_user("dana", "dana@example.com", "Password123", "Password123")
    state: dict = {}

    assert get_current_user(state) is None
    login_session(state, user)
    current = get_current_user(state)
    assert current is not None
    assert current["id"] == user.id
    assert current["username"] == "dana"

    state["active_conversation_id"] = "abc123"
    logout_session(state)
    assert get_current_user(state) is None
    assert "active_conversation_id" not in state
