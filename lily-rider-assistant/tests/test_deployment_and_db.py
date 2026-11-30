"""Tests verifying container startup safeguards and repeated SQLite database initialization."""

import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor

from database.db import get_db_connection, init_db

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_dockerfile_configures_gunicorn_preload():
    dockerfile_path = os.path.join(PROJECT_ROOT, "Dockerfile")
    with open(dockerfile_path, "r", encoding="utf-8") as f:
        dockerfile = f.read()

    assert 'CMD ["gunicorn", "--preload", "--bind", "0.0.0.0:5000", "--workers", "2", "--threads", "4", "app:app"]' in dockerfile


def test_repeated_fresh_database_initialization_succeeds(tmp_path):
    db_path = str(tmp_path / "fresh_subdir" / "lily.db")

    # Initialize an empty database and insert sample data
    init_db(db_path)
    conn = get_db_connection(db_path)
    try:
        fk_enabled = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk_enabled == 1

        busy_timeout = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
        assert busy_timeout >= 30000

        conn.execute(
            """
            INSERT INTO customer_messages (
                id, raw_command, detected_language, delay_minutes, reason,
                generated_message, rider_platform, customer_label,
                delivery_mode, delivery_status, provider_note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "MSG-INIT001",
                "Heavy traffic 5 min",
                "en",
                5,
                "heavy traffic",
                "Hi! I am delayed by about 5 minutes due to heavy traffic.",
                "General",
                "Current Customer",
                "SIMULATED_LOCAL",
                "SIMULATED_DELIVERED",
                "SIMULATED DELIVERY ONLY",
                "2026-11-30T00:00:00Z",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    # Repeated sequential and concurrent init_db() calls must be idempotent and lock-safe
    init_db(db_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(init_db, db_path) for _ in range(4)]
        for fut in futures:
            fut.result()

    verify_conn = sqlite3.connect(db_path)
    try:
        tables = {
            row[0]
            for row in verify_conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }
        assert {
            "customer_messages",
            "hazards",
            "hazard_confirmations",
            "activity_history",
            "notifications",
        }.issubset(tables)

        row_count = verify_conn.execute(
            "SELECT COUNT(*) FROM customer_messages WHERE id = 'MSG-INIT001';"
        ).fetchone()[0]
        assert row_count == 1
    finally:
        verify_conn.close()
