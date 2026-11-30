"""Expiry calculation and automatic hazard expiration service."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional


def now_utc() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def to_iso_utc(dt: datetime) -> str:
    """Format a datetime as UTC ISO-8601 string with Z suffix."""
    utc_dt = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(ts: str) -> datetime:
    """Parse an ISO-8601 UTC timestamp string into a timezone-aware datetime."""
    cleaned = ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_expiry_iso(created_dt: datetime, expiry_hours: int) -> str:
    """Compute expiry timestamp ISO string from creation time and duration in hours."""
    if expiry_hours < 1 or expiry_hours > 48:
        raise ValueError("Expiry hours must be between 1 and 48.")
    return to_iso_utc(created_dt + timedelta(hours=expiry_hours))


def remaining_minutes(expires_at_str: str, now_dt: Optional[datetime] = None) -> int:
    """Return non-negative remaining active minutes before a hazard expires."""
    ref = now_dt or now_utc()
    expires_dt = parse_iso_utc(expires_at_str)
    delta_seconds = (expires_dt - ref).total_seconds()
    return max(0, int(delta_seconds // 60))


def expire_stale_hazards(
    db: sqlite3.Connection, now_dt: Optional[datetime] = None
) -> int:
    """Mark active hazards past their expires_at timestamp as expired."""
    ref = now_dt or now_utc()
    ref_iso = to_iso_utc(ref)

    stale_rows = db.execute(
        """
        SELECT id, category, landmark
        FROM hazards
        WHERE status = 'active' AND expires_at <= ?
        """,
        (ref_iso,),
    ).fetchall()

    if not stale_rows:
        return 0

    stale_ids = [row["id"] for row in stale_rows]
    placeholders = ",".join("?" for _ in stale_ids)
    db.execute(
        f"UPDATE hazards SET status = 'expired' WHERE id IN ({placeholders})",
        stale_ids,
    )

    for row in stale_rows:
        location_note = row["landmark"] or "recorded coordinates"
        db.execute(
            """
            INSERT INTO activity_history (
                event_type, reference_id, title, summary, metadata_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "hazard_expired",
                row["id"],
                f"Hazard expired: {row['category']}",
                f"Report near {location_note} reached its expiry time and is no longer active.",
                json.dumps({"category": row["category"], "hazard_id": row["id"]}),
                ref_iso,
            ),
        )

    db.commit()
    return len(stale_rows)
