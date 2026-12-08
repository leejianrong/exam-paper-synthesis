"""Requests for access from the public front page's form, and who may read them.

One row per email address (stored lowercased): a repeat request updates the role and
``last_requested_at`` and counts it, never adds a row. ``SqliteAccessRequestStore`` keeps its
table in the documents database (``EXAM_DOCS_PATH``); ``pgstores.PgAccessRequestStore`` is its
Postgres sibling and passes the same contract tests. The list is the site's, not an owner's: only
an address in ``EXAM_ADMIN_EMAILS`` (comma-separated, case-insensitive; empty = nobody) may read it.
"""

from __future__ import annotations

import builtins
import os
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from .docstore import default_path

ROLES = ("teacher", "tutor", "parent", "other")
MAX_EMAIL = 254
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s.]+")

_DDL = """
CREATE TABLE IF NOT EXISTS access_requests (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  role TEXT NOT NULL,
  first_requested_at TEXT NOT NULL,
  last_requested_at TEXT NOT NULL,
  count INTEGER NOT NULL
);
"""


class InvalidRequest(ValueError):
    """The form's fields are wrong; the message is a plain sentence for the person."""


def clean(email: object, role: object) -> tuple[str, str]:
    """The stored form of a request's email and role, else raise ``InvalidRequest``."""
    address = email.strip().lower() if isinstance(email, str) else ""
    if not address or len(address) > MAX_EMAIL or not _EMAIL.fullmatch(address):
        raise InvalidRequest("Enter a valid email address.")
    if role not in ROLES:
        raise InvalidRequest("Choose whether you are a teacher, tutor, parent or other.")
    return address, str(role)


def admin_emails() -> set[str]:
    raw = os.environ.get("EXAM_ADMIN_EMAILS", "")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def is_admin(email: str | None) -> bool:
    return email is not None and email.strip().lower() in admin_emails()


def new_id() -> str:
    return uuid.uuid4().hex


class AccessRequestStore(Protocol):
    def record(self, email: str, role: str) -> None: ...
    def list(self) -> builtins.list[dict]: ...
    def delete(self, request_id: str) -> bool: ...


class SqliteAccessRequestStore:
    def __init__(self, path: Path):
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.executescript(_DDL)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._path), timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def record(self, email: str, role: str) -> None:
        now = datetime.now(UTC).isoformat()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO access_requests VALUES (?,?,?,?,?,1) ON CONFLICT(email) DO UPDATE "
                "SET role = excluded.role, last_requested_at = excluded.last_requested_at, "
                "count = access_requests.count + 1",
                (new_id(), email, role, now, now),
            )

    def list(self) -> builtins.list[dict]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM access_requests ORDER BY last_requested_at DESC, id"
            ).fetchall()
        return [dict(r) for r in rows]

    def delete(self, request_id: str) -> bool:
        with closing(self._connect()) as conn, conn:
            cur = conn.execute("DELETE FROM access_requests WHERE id = ?", (request_id,))
        return cur.rowcount > 0


@lru_cache(maxsize=8)
def _store_at(path: Path) -> SqliteAccessRequestStore:
    return SqliteAccessRequestStore(path)


def get_access_request_store() -> AccessRequestStore:
    """FastAPI dependency: Postgres when ``EXAM_DATABASE_URL`` is set, else SQLite."""
    from . import pgstores  # lazy: SQLite-only runs need no Postgres driver at import

    if url := pgstores.database_url():
        return pgstores.PgAccessRequestStore(pgstores.get_database(url))
    return _store_at(default_path())
