"""REST API endpoints for LILY rider notifications."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from database.db import get_db
from services.notification_service import (
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    sync_nearby_hazard_notifications,
)

notification_bp = Blueprint("notifications", __name__)


@notification_bp.get("/api/notifications")
def get_notifications():
    """List persisted notifications with optional category and unread filters."""
    category = request.args.get("category")
    unread_only = request.args.get("unread_only", "false").strip().lower() == "true"

    db = get_db()
    try:
        data = list_notifications(db, category=category, unread_only=unread_only)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(data)


@notification_bp.post("/api/notifications/sync-nearby")
def sync_nearby_notifications():
    """Generate non-duplicate alerts for active hazards strictly near the rider."""
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON body must be an object."}), 400

    raw_radius = payload.get("radius_km", current_app.config["DEFAULT_NEARBY_RADIUS_KM"])
    try:
        radius_km = float(raw_radius)
        if radius_km <= 0 or radius_km > 100:
            return jsonify({"error": "radius_km must be between 0 and 100."}), 400
    except (TypeError, ValueError):
        return jsonify({"error": "radius_km must be a valid number."}), 400

    db = get_db()
    try:
        created = sync_nearby_hazard_notifications(
            db=db,
            latitude=payload.get("lat"),
            longitude=payload.get("lng"),
            landmark_query=payload.get("landmark"),
            radius_km=radius_km,
        )
        listing = list_notifications(db)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "created_count": len(created),
            "created": created,
            "unread_count": listing["unread_count"],
        }
    )


@notification_bp.post("/api/notifications/<notification_id>/read")
def read_single_notification(notification_id: str):
    """Mark a single notification as read."""
    db = get_db()
    try:
        result = mark_notification_read(db, notification_id)
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404

    return jsonify(result)


@notification_bp.post("/api/notifications/read-all")
def read_all_notifications():
    """Mark all unread notifications as read."""
    db = get_db()
    result = mark_all_notifications_read(db)
    return jsonify(result)
