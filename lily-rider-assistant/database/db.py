"""SQLite database connection and schema initialization helpers."""

from __future__ import annotations

import os
import sqlite3
from typing import Optional

from flask import current_app, g

SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")


def get_db_connection(db_path: str) -> sqlite3.Connection:
    """Open a configured SQLite connection with row dict access and FK support."""
    parent_dir = os.path.dirname(os.path.abspath(db_path))
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30.0, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str) -> None:
    """Initialize SQLite tables from schema.sql if they do not already exist."""
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()
    conn = get_db_connection(db_path)
    try:
        conn.executescript(schema_sql)
        conn.commit()
    finally:
        conn.close()


def get_db() -> sqlite3.Connection:
    """Get or create the per-request SQLite connection stored in flask.g."""
    db: Optional[sqlite3.Connection] = g.get("db")
    if db is None:
        db_path = current_app.config["DATABASE_PATH"]
        db = get_db_connection(db_path)
        g.db = db
    return db


def close_db(exception: Optional[BaseException] = None) -> None:
    """Close the per-request SQLite connection on teardown."""
    db: Optional[sqlite3.Connection] = g.pop("db", None)
    if db is not None:
        db.close()
