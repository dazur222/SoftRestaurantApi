import json
import logging
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator

from fastapi import HTTPException, status

logger = logging.getLogger(__name__)


def _database_path() -> Path:
    project_root = Path(__file__).resolve().parents[2]
    configured_path = os.getenv("INCOMING_POSTS_DB")
    path = Path(configured_path).expanduser() if configured_path else (
        project_root / "data" / "incoming_posts.sqlite3"
    )
    if not path.is_absolute():
        path = project_root / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def _database_connection() -> Generator[sqlite3.Connection, None, None]:
    connection = None
    try:
        connection = sqlite3.connect(_database_path(), timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS incoming_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                received_at TEXT NOT NULL,
                content_type TEXT NOT NULL,
                payload TEXT NOT NULL
            )
            """
        )
        yield connection
        connection.commit()
    except (OSError, sqlite3.Error) as exc:
        logger.exception("Could not access the incoming post archive")
        if connection is not None:
            connection.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Incoming post archive unavailable",
        ) from exc
    finally:
        if connection is not None:
            connection.close()


def save_incoming_post(payload: str, content_type: str) -> dict[str, int | str]:
    received_at = datetime.now(timezone.utc).isoformat()
    with _database_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO incoming_posts (received_at, content_type, payload)
            VALUES (?, ?, ?)
            """,
            (received_at, content_type, payload),
        )
        post_id = cursor.lastrowid
    if post_id is None:
        raise RuntimeError("SQLite did not return an ID for the saved post")
    return {"id": post_id, "received_at": received_at}


def list_incoming_posts(limit: int, offset: int) -> dict[str, Any]:
    with _database_connection() as connection:
        total = connection.execute(
            "SELECT COUNT(*) FROM incoming_posts"
        ).fetchone()[0]
        rows = connection.execute(
            """
            SELECT id, received_at, content_type, payload
            FROM incoming_posts
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
    return {
        "items": [
            {
                "id": row["id"],
                "received_at": row["received_at"],
                "content_type": row["content_type"],
                "payload": json.loads(row["payload"]),
            }
            for row in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(rows) < total,
    }
