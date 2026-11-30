"""Community road hazard reporting, confirmation, and nearby filtering service."""

from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any, Dict, List, Optional

from services.expiry_service import (
    compute_expiry_iso,
    expire_stale_hazards,
    now_utc,
    remaining_minutes,
    to_iso_utc,
)
from services.location_service import (
    format_location_summary,
    haversine_distance_km,
    validate_coordinates,
)

HAZARD_CATEGORIES: List[str] = [
    "Fallen electric pole",
    "Road blockage",
    "Waterlogging",
    "Accident",
    "Road damage",
    "Other hazards",
]

CATEGORY_LOOKUP: Dict[str, str] = {cat.lower(): cat for cat in HAZARD_CATEGORIES}
CATEGORY_LOOKUP.update(
    {
        "fallen pole": "Fallen electric pole",
        "electric pole": "Fallen electric pole",
        "roadblock": "Road blockage",
        "road blocked": "Road blockage",
        "water logging": "Waterlogging",
        "flooding": "Waterlogging",
        "pothole": "Road damage",
        "other": "Other hazards",
    }
)


def normalize_category(category: str) -> str:
    """Normalize and validate hazard category against supported categories."""
    cleaned = (category or "").strip()
    matched = CATEGORY_LOOKUP.get(cleaned.lower())
    if not matched:
        raise ValueError(
            f"Unsupported hazard category '{category}'. Allowed: {', '.join(HAZARD_CATEGORIES)}"
        )
    return matched


def build_verification_label(confirmation_count: int) -> str:
    """Never mark a single-rider report as verified."""
    if confirmation_count <= 1:
        return "Unverified (1 rider report)"
    return f"Community corroborated ({confirmation_count} rider reports)"


def _serialize_hazard(row: sqlite3.Row, distance_km: Optional[float] = None) -> dict:
    """Convert a SQLite hazard row into an API-ready dictionary."""
    data = {
        "id": row["id"],
        "category": row["category"],
        "description": row["description"],
        "raw_command": row["raw_command"],
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "landmark": row["landmark"],
        "location_summary": format_location_summary(
            row["latitude"], row["longitude"], row["landmark"]
        ),
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "remaining_minutes": (
            remaining_minutes(row["expires_at"]) if row["status"] == "active" else 0
        ),
        "confirmation_count": row["confirmation_count"],
        "status": row["status"],
        "is_verified": False,
        "verification_label": build_verification_label(row["confirmation_count"]),
    }
    if distance_km is not None:
        data["distance_km"] = distance_km
    return data


def create_hazard(
    db: sqlite3.Connection,
    category: str,
    description: str,
    latitude: Any = None,
    longitude: Any = None,
    landmark: Optional[str] = None,
    raw_command: Optional[str] = None,
    expiry_hours: int = 4,
) -> dict:
    """Create and persist a new unverified road hazard report."""
    normalized_category = normalize_category(category)
    clean_description = (description or "").strip()
    if not clean_description:
        raise ValueError("Hazard description is required.")

    lat_val, lng_val = validate_coordinates(latitude, longitude)
    clean_landmark = (landmark or "").strip() or None

    if lat_val is None and clean_landmark is None:
        raise ValueError(
            "Please provide GPS coordinates or enter a nearby landmark."
        )

    try:
        hours_int = int(expiry_hours)
    except (TypeError, ValueError) as exc:
        raise ValueError("Expiry hours must be an integer between 1 and 48.") from exc

    created_dt = now_utc()
    created_iso = to_iso_utc(created_dt)
    expires_iso = compute_expiry_iso(created_dt, hours_int)

    hazard_id = f"HAZ-{uuid.uuid4().hex[:8].upper()}"
    verification_label = build_verification_label(1)

    db.execute(
        """
        INSERT INTO hazards (
            id, category, description, raw_command, latitude, longitude,
            landmark, created_at, expires_at, confirmation_count, status, verification_label
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'active', ?)
        """,
        (
            hazard_id,
            normalized_category,
            clean_description,
            (raw_command or clean_description).strip(),
            lat_val,
            lng_val,
            clean_landmark,
            created_iso,
            expires_iso,
            verification_label,
        ),
    )

    location_label = format_location_summary(lat_val, lng_val, clean_landmark)
    db.execute(
        """
        INSERT INTO activity_history (
            event_type, reference_id, title, summary, metadata_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "hazard_reported",
            hazard_id,
            f"Hazard reported: {normalized_category}",
            f"{clean_description} ({location_label}) — {verification_label}",
            json.dumps(
                {
                    "hazard_id": hazard_id,
                    "category": normalized_category,
                    "has_gps": lat_val is not None,
                    "landmark": clean_landmark,
                }
            ),
            created_iso,
        ),
    )
    db.commit()

    row = db.execute("SELECT * FROM hazards WHERE id = ?", (hazard_id,)).fetchone()
    return _serialize_hazard(row)


def list_hazards(
    db: sqlite3.Connection,
    include_expired: bool = False,
    category: Optional[str] = None,
) -> List[dict]:
    """List hazards after expiring any stale reports."""
    expire_stale_hazards(db)

    query = "SELECT * FROM hazards WHERE 1=1"
    params: List[Any] = []

    if not include_expired:
        query += " AND status = 'active'"

    if category and category.strip().lower() != "all":
        normalized = normalize_category(category)
        query += " AND category = ?"
        params.append(normalized)

    query += " ORDER BY created_at DESC"
    rows = db.execute(query, params).fetchall()
    return [_serialize_hazard(row) for row in rows]


def confirm_hazard(
    db: sqlite3.Connection,
    hazard_id: str,
    confirmed_by: str = "Fellow Rider",
    note: Optional[str] = None,
) -> dict:
    """Allow another rider to confirm an active hazard report."""
    expire_stale_hazards(db)

    row = db.execute("SELECT * FROM hazards WHERE id = ?", (hazard_id,)).fetchone()
    if row is None:
        raise LookupError(f"Hazard report '{hazard_id}' was not found.")

    if row["status"] != "active":
        raise ValueError("This hazard report has expired and can no longer be confirmed.")

    new_count = int(row["confirmation_count"]) + 1
    new_label = build_verification_label(new_count)
    now_iso = to_iso_utc(now_utc())
    clean_actor = (confirmed_by or "Fellow Rider").strip() or "Fellow Rider"
    clean_note = (note or "").strip() or None

    db.execute(
        """
        UPDATE hazards
        SET confirmation_count = ?, verification_label = ?
        WHERE id = ?
        """,
        (new_count, new_label, hazard_id),
    )
    db.execute(
        """
        INSERT INTO hazard_confirmations (hazard_id, confirmed_by, note, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (hazard_id, clean_actor, clean_note, now_iso),
    )
    db.execute(
        """
        INSERT INTO activity_history (
            event_type, reference_id, title, summary, metadata_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "hazard_confirmed",
            hazard_id,
            f"Hazard confirmed: {row['category']}",
            f"Confirmed by {clean_actor}. Total confirmations: {new_count}.",
            json.dumps({"hazard_id": hazard_id, "confirmation_count": new_count}),
            now_iso,
        ),
    )
    db.commit()

    updated = db.execute("SELECT * FROM hazards WHERE id = ?", (hazard_id,)).fetchone()
    return _serialize_hazard(updated)


def get_nearby_hazards(
    db: sqlite3.Connection,
    latitude: Any = None,
    longitude: Any = None,
    landmark_query: Optional[str] = None,
    radius_km: float = 5.0,
) -> List[dict]:
    """Return active hazards filtered by GPS radius and/or landmark text."""
    expire_stale_hazards(db)

    lat_val, lng_val = validate_coordinates(latitude, longitude)
    clean_query = (landmark_query or "").strip().lower()

    rows = db.execute(
        "SELECT * FROM hazards WHERE status = 'active' ORDER BY created_at DESC"
    ).fetchall()

    results: List[dict] = []
    for row in rows:
        dist: Optional[float] = None
        if lat_val is not None and lng_val is not None and row["latitude"] is not None:
            dist = haversine_distance_km(
                lat_val, lng_val, float(row["latitude"]), float(row["longitude"])
            )
            if dist <= radius_km:
                results.append(_serialize_hazard(row, distance_km=dist))
            continue

        if clean_query:
            haystack = f"{row['landmark'] or ''} {row['description']} {row['category']}".lower()
            if clean_query in haystack:
                results.append(_serialize_hazard(row))
            continue

        # When no filter is provided, return all active hazards
        if lat_val is None and not clean_query:
            results.append(_serialize_hazard(row))

    if lat_val is not None:
        results.sort(key=lambda item: item.get("distance_km", 999999.0))
    return results
