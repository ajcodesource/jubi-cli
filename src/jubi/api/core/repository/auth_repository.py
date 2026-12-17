from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime
from typing import Any, LiteralString

from psycopg import Connection, Cursor

# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------

INSERT_USER = """
    INSERT INTO users (username, password)
    VALUES (%s, %s)
    RETURNING user_id
"""


SELECT_PASSWORD_HASH = """
    SELECT password
    FROM users
    WHERE username = %s
"""

INSERT_API_KEY = """
    INSERT INTO api_keys (user_id, api_key)
    VALUES (%s, %s)
    RETURNING created_on
"""

SELECT_USER_ID_BY_USERNAME = """
    SELECT users.user_id
    FROM users
    WHERE username = %s
"""


SELECT_USER_ID_BY_API_KEY = """
    SELECT users.user_id
    FROM users
    INNER JOIN api_keys ON api_keys.user_id = users.user_id
    WHERE api_keys.api_key = %s
      AND api_keys.revoked_on IS NULL
"""

REVOKE_API_KEYS = """
    UPDATE api_keys
    SET revoked_on = NOW()
    WHERE api_keys.user_id = %s
      AND revoked_on IS NULL
    RETURNING revoked_on
"""


# ---------------------------------------------------------------------------
# Cursor helpers: each runs one statement on a cursor that is already inside
# a transaction, so several of them can be combined into one transaction.
# ---------------------------------------------------------------------------


def _fetch_one(cursor: Cursor, query: LiteralString, params: tuple) -> tuple | None:
    cursor.execute(query, params)
    return cursor.fetchone()


def _fetch_value(cursor: Cursor, query: LiteralString, params: tuple) -> Any | None:
    row = _fetch_one(cursor, query, params)
    return None if row is None else row[0]


def _insert_api_key(cursor: Cursor, user_id: int, api_key_hash: str) -> datetime:
    created_on = _fetch_value(cursor, INSERT_API_KEY, (user_id, api_key_hash))
    assert created_on is not None  # INSERT ... RETURNING always returns a row
    return created_on


class AuthRepository:
    def __init__(self, db_connection: Connection):
        self.connection = db_connection

    @contextmanager
    def _transaction(self) -> Generator[Cursor]:
        """Open a transaction and yield a cursor inside it."""
        with self.connection.transaction(), self.connection.cursor() as cursor:
            yield cursor

    # --- users -------------------------------------------------------------

    def add_user(
        self, username: str, passwd: str, api_key: str
    ) -> tuple[int, datetime]:
        """Create a user and their first API key. Returns (user_id, created_on)."""
        with self._transaction() as cursor:
            user_id = _fetch_value(cursor, INSERT_USER, (username, passwd))
            assert user_id is not None  # INSERT ... RETURNING always returns a row
            created_on = _insert_api_key(cursor, user_id, api_key)
            return (user_id, created_on)

    def get_password_hash(self, username: str) -> str | None:
        with self._transaction() as cursor:
            res = _fetch_value(cursor, SELECT_PASSWORD_HASH, (username,))
            return res

    def get_user_id_by_username(self, username: str):
        with self._transaction() as cursor:
            return _fetch_value(cursor, SELECT_USER_ID_BY_USERNAME, (username,))

    # --- API keys ----------------------------------------------------------

    def get_user_by_api_key(self, api_key_hash: str) -> int | None:
        with self._transaction() as cursor:
            return _fetch_value(cursor, SELECT_USER_ID_BY_API_KEY, (api_key_hash,))

    def revoke_api_keys(self, user_id: int) -> datetime | None:
        """Revoke the user's active key(s). Returns revoked_on, or None if none were active."""
        with self._transaction() as cursor:
            return _fetch_value(cursor, REVOKE_API_KEYS, (user_id,))

    def insert_api_key_for_user_id(self, api_key_hash: str, user_id: int):
        with self._transaction() as cursor:
            return _insert_api_key(cursor, user_id, api_key_hash)

    def rotate_keys(self, username: str, new_api_key_hash: str):
        with self._transaction() as cursor:
            user_id = _fetch_value(cursor, SELECT_USER_ID_BY_USERNAME, (username,))
            _fetch_value(cursor, REVOKE_API_KEYS, (user_id,))

            if user_id is None:
                return None

            return _insert_api_key(cursor, user_id, new_api_key_hash)
