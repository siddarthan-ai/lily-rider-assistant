"""Health, dashboard, unified voice routing, and activity history endpoints."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from database.db import get_db
from services.expiry_service import expire_stale_hazards, now_utc, to_iso_utc
from services.hazard_service import HAZARD_CATEGORIES, list_hazards
from services.message_service import generate_customer_message
from services.notification_service import ensure_default_notifications, get_unread_count
from services.speech_commands import get_command_parser

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/api/health")
def health_check():
    """Return service health and active offline/simulation mode metadata."""
    db_status = "connected"
    try:
        db = get_db()
        db.execute("SELECT 1").fetchone()
    except Exception:
        db_status = "error"
        return (
            jsonify(
                {
                    "status": "degraded",
                    "app": current_app.config["APP_NAME"],
                    "database": db_status,
                    "timestamp": to_iso_utc(now_utc()),
                }
            ),
            500,
        )

    return jsonify(
        {
            "status": "ok",
            "app": current_app.config["APP_NAME"],
            "tagline": current_app.config["TAGLINE"],
            "database": db_status,
            "ai_mode": "local_rule_based"
            if current_app.config.get("AI_PROVIDER", "local") == "local"
            or not current_app.config.get("AI_API_KEY")
            else current_app.config["AI_PROVIDER"],
            "messaging_mode": "simulated_local",
            "api_keys_required": False,
            "timestamp": to_iso_utc(now_utc()),
        }
    )


@dashboard_bp.get("/api/dashboard")
def get_dashboard():
    """Return dashboard summary metrics, active hazards, and recent activity."""
    db = get_db()
    expire_stale_hazards(db)
    ensure_default_notifications(db)
    unread_notifications = get_unread_count(db)

    active_hazards = list_hazards(db, include_expired=False)
    total_hazards = db.execute("SELECT COUNT(*) AS cnt FROM hazards").fetchone()["cnt"]
    total_messages = db.execute(
        "SELECT COUNT(*) AS cnt FROM customer_messages"
    ).fetchone()["cnt"]

    activity_rows = db.execute(
        """
        SELECT id, event_type, reference_id, title, summary, created_at
        FROM activity_history
        ORDER BY created_at DESC, id DESC
        LIMIT 8
        """
    ).fetchall()

    return jsonify(
        {
            "app": current_app.config["APP_NAME"],
            "tagline": current_app.config["TAGLINE"],
            "active_hazard_count": len(active_hazards),
            "total_hazards_reported": total_hazards,
            "total_messages_sent_simulated": total_messages,
            "unread_notification_count": unread_notifications,
            "active_hazards": active_hazards[:5],
            "recent_activity": [dict(row) for row in activity_rows],
            "categories": HAZARD_CATEGORIES,
            "defaults": {
                "expiry_hours": current_app.config["DEFAULT_HAZARD_EXPIRY_HOURS"],
                "nearby_radius_km": current_app.config["DEFAULT_NEARBY_RADIUS_KM"],
            },
        }
    )


@dashboard_bp.get("/api/history")
def get_history():
    """Return chronological activity history across updates and hazard alerts."""
    db = get_db()
    expire_stale_hazards(db)
    ensure_default_notifications(db)
    unread_notifications = get_unread_count(db)

    event_type = (request.args.get("type") or "").strip()
    raw_limit = request.args.get("limit", "50")
    try:
        limit = max(1, min(200, int(raw_limit)))
    except ValueError:
        return jsonify({"error": "limit must be a valid integer."}), 400

    query = """
        SELECT id, event_type, reference_id, title, summary, metadata_json, created_at
        FROM activity_history
    """
    params = []
    if event_type and event_type != "all":
        query += " WHERE event_type = ?"
        params.append(event_type)

    query += " ORDER BY created_at DESC, id DESC LIMIT ?"
    params.append(limit)

    rows = db.execute(query, params).fetchall()
    events = [dict(row) for row in rows]
    return jsonify({"events": events, "count": len(events)})


@dashboard_bp.post("/api/voice/parse")
def parse_general_voice_command():
    """Parse any voice command from the Home assistant and route to the right module."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON request body is required."}), 400

    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Field 'text' must be a non-empty string."}), 400

    platform = str(payload.get("platform") or "General")
    parser = get_command_parser(
        current_app.config.get("AI_PROVIDER", "local"),
        current_app.config.get("AI_API_KEY", ""),
    )
    parsed = parser.parse(text)
    result = parsed.to_dict()

    if parsed.intent == "customer_update" and not parsed.needs_clarification:
        result["generated_message"] = generate_customer_message(
            delay_minutes=parsed.delay_minutes,
            reason=parsed.reason,
            rider_platform=platform,
            detected_language=parsed.detected_language,
            additional_context=parsed.additional_context,
        )
    else:
        result["generated_message"] = None

    return jsonify(result)
