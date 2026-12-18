"""MongoDB connection management and collection/index setup."""

from __future__ import annotations

from typing import Optional
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.config import Settings, get_settings


class DatabaseError(Exception):
    """Raised when MongoDB cannot be reached or an operation fails."""


class DatabaseManager:
    """Manages the PyMongo client, database handle, and required indexes."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self._settings = settings or get_settings()
        self._client: Optional[MongoClient] = None
        self._db: Optional[Database] = None

    def connect(self) -> Database:
        """Connect to MongoDB, verify connectivity, and ensure indexes exist."""
        if self._db is not None:
            return self._db

        try:
            self._settings.validate_database()
        except ValueError as exc:
            raise DatabaseError(str(exc)) from exc

        try:
            client = MongoClient(
                self._settings.mongodb_uri,
                serverSelectionTimeoutMS=5000,
                connectTimeoutMS=5000,
            )
            client.admin.command("ping")
            db = client[self._settings.mongodb_db_name]
            self.ensure_indexes(db)
            self._client = client
            self._db = db
            return db
        except PyMongoError as exc:
            raise DatabaseError(
                "Unable to connect to MongoDB. Please verify MONGODB_URI and network access."
            ) from exc

    @staticmethod
    def ensure_indexes(db: Database) -> None:
        """Create indexes required for authentication and user-isolated chat queries."""
        db.users.create_index([("username_lower", ASCENDING)], unique=True)
        db.users.create_index([("email_lower", ASCENDING)], unique=True)

        db.conversations.create_index([("user_id", ASCENDING), ("updated_at", DESCENDING)])
        db.messages.create_index(
            [("conversation_id", ASCENDING), ("user_id", ASCENDING), ("created_at", ASCENDING)]
        )

    def close(self) -> None:
        """Close the underlying MongoClient if connected."""
        if self._client is not None:
            self._client.close()
            self._client = None
            self._db = None
