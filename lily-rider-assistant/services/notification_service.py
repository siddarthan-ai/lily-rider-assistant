"""In-app notification persistence, deduplication, and nearby hazard alert service."""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any, Dict, List, Optional

from services.expiry_service import now_utc, to_iso_utc
from services.hazard_service import get_nearby_hazards

NOTIFICATION_CATEGORIES: List[str] = [
    "Nearby road hazard alerts",
    "Customer delivery update status",
    "Earnings summaries",
    "Rider safety reminders",
    "System notifications",
]

CATEGORY_NORMALIZER: Dict[str, str] = {c.lower(): c for c in NOTIFICATION_CATEGORIES}


def normalize_notification_category(category: str) -> str:
    """Validate and normalize notification category names."""
    cleaned = (category or "").strip()
    matched = CATEGORY_NORMALIZER.get(cleaned.lower())
    if not matched:
        raise ValueError(
            f"Unsupported notification category '{category}'. Allowed: {', '.join(NOTIFICATION_CATEGORIES)}"
        )
    return matched


def _serialize_notification(row: sqlite3.Row) -> dict:
    """Convert a SQLite notification row into an API-ready dictionary."""
    source_type = row["source_type"]
    return {
        "id": row["id"],
        "category": row["category"],
        "title": row["title"],
        "description": row["description"],
        "source_type": source_type,
        "is_simulated": source_type == "simulated",
        "reference_id": row["reference_id"],
        "is_read": bool(row["is_read"]),
        "created_at": row["created_at"],
    }


def create_notification(
    db: sqlite3.Connection,
    category: str,
    title: str,
    description: str,
    source_type: str = "simulated",
    reference_id: Optional[str] = None,
    dedup_key: Optional[str] = None,
) -> Optional[dict]:
    """Persist a notification while preventing duplicates via dedup_key."""
    normalized_category = normalize_notification_category(category)
    clean_title = (title or "").strip()
    clean_desc = (description or "").strip()
    if not clean_title or not clean_desc:
        raise ValueError("Notification title and description are required.")

    if dedup_key:
        existing = db.execute(
            "SELECT * FROM notifications WHERE dedup_key = ?", (dedup_key,)
        ).fetchone()
        if existing is not None:
            return None

    notif_id = f"NTF-{uuid.uuid4().hex[:8].upper()}"
    created_at = to_iso_utc(now_utc())

    cursor = db.execute(
        """
        INSERT OR IGNORE INTO notifications (
            id, category, title, description, source_type,
            reference_id, dedup_key, is_read, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (
            notif_id,
            normalized_category,
            clean_title,
            clean_desc,
            source_type,
            reference_id,
            dedup_key,
            created_at,
        ),
    )
    db.commit()

    if cursor.rowcount == 0:
        return None

    row = db.execute("SELECT * FROM notifications WHERE id = ?", (notif_id,)).fetchone()
    return _serialize_notification(row)


def ensure_default_notifications(db: sqlite3.Connection) -> None:
    """Create initial non-duplicate system, safety, and simulated earnings notices."""
    today_tag = now_utc().strftime("%Y-%m-%d")

    create_notification(
        db=db,
        category="System notifications",
        title="Offline & Simulation Mode Active",
        description=(
            "LILY runs locally without paid AI API keys. In-app alerts are stored in SQLite; "
            "no real-time external push notification server is active."
        ),
        source_type="system",
        dedup_key="system:offline-mode-v1",
    )

    create_notification(
        db=db,
        category="Rider safety reminders",
        title="Stationary Use Safety Reminder",
        description=(
            "Pull over and park safely before speaking commands, checking hazards, or confirming customer updates."
        ),
        source_type="local_reminder",
        dedup_key=f"safety-reminder:{today_tag}",
    )

    create_notification(
        db=db,
        category="Earnings summaries",
        title="Simulated Shift Summary: ₹840 gross (₹705 est. net)",
        description=(
            "Simulated demo shift data: 14 accepted, 12 delivered, 38.4 km, ₹135 est. fuel. "
            "Not connected to a live delivery platform."
        ),
        source_type="simulated",
        dedup_key=f"earnings-demo:{today_tag}",
    )


def sync_nearby_hazard_notifications(
    db: sqlite3.Connection,
    latitude: Any = None,
    longitude: Any = None,
    landmark_query: Optional[str] = None,
    radius_km: float = 5.0,
) -> List[dict]:
    """Generate deduplicated alerts strictly for active hazards matching nearby criteria."""
    has_gps = (
        latitude is not None
        and longitude is not None
        and str(latitude).strip() != ""
        and str(longitude).strip() != ""
    )
    has_landmark = bool((landmark_query or "").strip())

    # Do not generate nearby hazard notifications without a rider location or landmark filter
    if not has_gps and not has_landmark:
        return []

    nearby = get_nearby_hazards(
        db=db,
        latitude=latitude,
        longitude=longitude,
        landmark_query=landmark_query,
        radius_km=radius_km,
    )

    created: List[dict] = []
    for hazard in nearby:
        dist_note = (
            f" ({hazard['distance_km']} km away)"
            if isinstance(hazard.get("distance_km"), (int, float))
            else ""
        )
        title = f"Nearby {hazard['category']}{dist_note}"
        desc = (
            f"{hazard['description']} at {hazard['location_summary']}. "
            f"Status: {hazard['verification_label']}."
        )
        item = create_notification(
            db=db,
            category="Nearby road hazard alerts",
            title=title,
            description=desc,
            source_type="local_community",
            reference_id=hazard["id"],
            dedup_key=f"nearby-hazard:{hazard['id']}",
        )
        if item is not None:
            created.append(item)

    return created


def get_unread_count(db: sqlite3.Connection) -> int:
    """Return total unread notification count."""
    row = db.execute(
        "SELECT COUNT(*) AS cnt FROM notifications WHERE is_read = 0"
    ).fetchone()
    return int(row["cnt"])


def list_notifications(
    db: sqlite3.Connection,
    category: Optional[str] = None,
    unread_only: bool = False,
) -> dict:
    """Return persisted notifications filtered by category and read state."""
    ensure_default_notifications(db)

    query = "SELECT * FROM notifications WHERE 1=1"
    params: List[Any] = []

    if category and category.strip().lower() != "all":
        normalized = normalize_notification_category(category)
        query += " AND category = ?"
        params.append(normalized)

    if unread_only:
        query += " AND is_read = 0"

    query += " ORDER BY created_at DESC, rowid DESC"
    rows = db.execute(query, params).fetchall()
    items = [_serialize_notification(row) for row in rows]

    return {
        "notifications": items,
        "count": len(items),
        "unread_count": get_unread_count(db),
        "categories": NOTIFICATION_CATEGORIES,
    }


def mark_notification_read(db: sqlite3.Connection, notification_id: str) -> dict:
    """Mark an individual notification as read."""
    row = db.execute(
        "SELECT * FROM notifications WHERE id = ?", (notification_id,)
    ).fetchone()
    if row is None:
        raise LookupError(f"Notification '{notification_id}' was not found.")

    if not row["is_read"]:
        db.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = ?", (notification_id,)
        )
        db.commit()
        row = db.execute(
            "SELECT * FROM notifications WHERE id = ?", (notification_id,)
        ).fetchone()

    return {
        "notification": _serialize_notification(row),
        "unread_count": get_unread_count(db),
    }


def mark_all_notifications_read(db: sqlite3.Connection) -> dict:
    """Mark every unread notification as read."""
    cursor = db.execute("UPDATE notifications SET is_read = 1 WHERE is_read = 0")
    db.commit()
    return {
        "marked_count": cursor.rowcount,
        "unread_count": get_unread_count(db),
    }
