"""SQLite connection factory with foreign keys and WAL mode enabled."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


@contextmanager
def connect(db_path: Path | str) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection configured for safety and dictionary-like row access.

    Always closes the connection handle on exit (Python's raw sqlite3 connection
    context manager only commits/rolls back and leaves the handle open).
    """
    path = Path(db_path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(path))
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        if str(path) != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Run a block inside a SQLite transaction, rolling back on any error."""
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
