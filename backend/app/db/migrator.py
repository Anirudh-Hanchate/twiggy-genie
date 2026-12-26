"""Versioned SQL migration runner backed by schema_migrations."""

from __future__ import annotations

import hashlib
import logging
import sqlite3
from pathlib import Path

from app.db.connection import connect

logger = logging.getLogger(__name__)

DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def _ensure_migrations_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            checksum TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        );
        """
    )
    conn.commit()


def _sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def run_migrations(
    db_path: Path | str,
    migrations_dir: Path | None = None,
) -> list[str]:
    """Apply all pending SQL migration files in sorted filename order.

    Returns the list of migration versions applied during this run.
    Raises RuntimeError if an already-applied migration's checksum has changed.
    """
    target_dir = migrations_dir or DEFAULT_MIGRATIONS_DIR
    if not target_dir.is_dir():
        raise FileNotFoundError(f"Migrations directory not found: {target_dir}")

    sql_files = sorted(target_dir.glob("*.sql"))
    applied_now: list[str] = []

    with connect(db_path) as conn:
        _ensure_migrations_table(conn)

        existing_rows = conn.execute(
            "SELECT version, checksum FROM schema_migrations"
        ).fetchall()
        applied_map = {row["version"]: row["checksum"] for row in existing_rows}

        for sql_file in sql_files:
            version = sql_file.stem
            sql_text = sql_file.read_text(encoding="utf-8")
            checksum = _sha256(sql_text)

            if version in applied_map:
                if applied_map[version] != checksum:
                    raise RuntimeError(
                        f"Migration checksum mismatch for '{version}'. "
                        "Do not edit applied migrations; add a new migration file instead."
                    )
                continue

            logger.info("Applying migration %s (%s)", version, sql_file.name)
            try:
                conn.executescript(sql_text)
                conn.execute(
                    "INSERT INTO schema_migrations (version, filename, checksum) VALUES (?, ?, ?)",
                    (version, sql_file.name, checksum),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise

            applied_now.append(version)

    return applied_now
