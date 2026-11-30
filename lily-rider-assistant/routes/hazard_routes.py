"""Community road hazard reporting, confirmation, and nearby lookup endpoints."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from database.db import get_db
from services.hazard_service import (
    HAZARD_CATEGORIES,
    confirm_hazard,
    create_hazard,
    get_nearby_hazards,
    list_hazards,
)
from services.notification_service import sync_nearby_hazard_notifications
from services.speech_commands import get_command_parser

hazard_bp = Blueprint("hazards", __name__)


@hazard_bp.get("/api/hazards")
def get_hazards():
    """List active (or all) community road hazard reports."""
    include_expired = (
        request.args.get("include_expired", "false").strip().lower() == "true"
    )
    category = request.args.get("category")

    db = get_db()
    try:
        hazards = list_hazards(db, include_expired=include_expired, category=category)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    active_count = sum(1 for item in hazards if item["status"] == "active")
    return jsonify(
        {
            "hazards": hazards,
            "count": len(hazards),
            "active_count": active_count,
            "categories": HAZARD_CATEGORIES,
        }
    )


@hazard_bp.post("/api/hazards/parse")
def parse_hazard_voice():
    """Parse a rider's spoken hazard description into category and metadata."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON request body is required."}), 400

    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Field 'text' must be a non-empty string."}), 400

    parser = get_command_parser(
        current_app.config.get("AI_PROVIDER", "local"),
        current_app.config.get("AI_API_KEY", ""),
    )
    parsed = parser.parse(text, mode_hint="hazard")
    return jsonify(parsed.to_dict())


@hazard_bp.post("/api/hazards")
def post_hazard():
    """Create and persist a new unverified road hazard report in SQLite."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON request body is required."}), 400

    raw_text = payload.get("text") or payload.get("raw_command") or ""
    category = payload.get("category")
    description = payload.get("description")
    landmark = payload.get("landmark")

    # Allow direct voice-text submission by parsing category/description if omitted
    if (not category or not description) and isinstance(raw_text, str) and raw_text.strip():
        parser = get_command_parser(
            current_app.config.get("AI_PROVIDER", "local"),
            current_app.config.get("AI_API_KEY", ""),
        )
        parsed = parser.parse(raw_text, mode_hint="hazard")
        category = category or parsed.hazard_category or "Other hazards"
        description = description or parsed.description
        landmark = landmark or parsed.extracted_landmark

    if not category or not isinstance(category, str):
        return jsonify({"error": "Field 'category' is required."}), 400
    if not description or not isinstance(description, str):
        return jsonify({"error": "Field 'description' is required."}), 400

    expiry_hours = payload.get(
        "expiry_hours", current_app.config["DEFAULT_HAZARD_EXPIRY_HOURS"]
    )
    try:
        expiry_int = int(expiry_hours)
    except (TypeError, ValueError):
        return jsonify({"error": "expiry_hours must be an integer."}), 400

    min_h = current_app.config["MIN_HAZARD_EXPIRY_HOURS"]
    max_h = current_app.config["MAX_HAZARD_EXPIRY_HOURS"]
    if expiry_int < min_h or expiry_int > max_h:
        return (
            jsonify(
                {"error": f"expiry_hours must be between {min_h} and {max_h} hours."}
            ),
            400,
        )

    db = get_db()
    try:
        created = create_hazard(
            db=db,
            category=category,
            description=description,
            latitude=payload.get("latitude"),
            longitude=payload.get("longitude"),
            landmark=landmark,
            raw_command=raw_text or description,
            expiry_hours=expiry_int,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    # Generate nearby hazard alert only when rider location/landmark context is supplied
    rider_lat = payload.get("rider_lat")
    rider_lng = payload.get("rider_lng")
    rider_landmark = payload.get("rider_landmark")
    if (rider_lat is not None and rider_lng is not None) or rider_landmark:
        try:
            sync_nearby_hazard_notifications(
                db=db,
                latitude=rider_lat,
                longitude=rider_lng,
                landmark_query=rider_landmark,
                radius_km=current_app.config["DEFAULT_NEARBY_RADIUS_KM"],
            )
        except ValueError:
            pass

    return (
        jsonify(
            {
                "hazard": created,
                "spoken_confirmation": (
                    f"Hazard alert saved under {created['category']}. "
                    "Marked as unverified until confirmed by other riders."
                ),
            }
        ),
        201,
    )


@hazard_bp.post("/api/hazards/<hazard_id>/confirm")
def post_confirm_hazard(hazard_id: str):
    """Confirm an existing active hazard report, increasing corroboration count."""
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON body must be an object."}), 400

    confirmed_by = str(payload.get("confirmed_by") or "Fellow Rider")
    note = payload.get("note")

    db = get_db()
    try:
        updated = confirm_hazard(
            db=db, hazard_id=hazard_id, confirmed_by=confirmed_by, note=note
        )
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "hazard": updated,
            "spoken_confirmation": (
                f"Thank you. Hazard confirmation recorded. "
                f"Total confirmations: {updated['confirmation_count']}."
            ),
        }
    )


@hazard_bp.get("/api/hazards/nearby")
def nearby_hazards():
    """Return active hazards filtered by coordinates radius and/or landmark query."""
    lat = request.args.get("lat")
    lng = request.args.get("lng")
    landmark = request.args.get("landmark")
    raw_radius = request.args.get(
        "radius_km", str(current_app.config["DEFAULT_NEARBY_RADIUS_KM"])
    )

    try:
        radius_km = float(raw_radius)
        if radius_km <= 0 or radius_km > 100:
            return jsonify({"error": "radius_km must be between 0 and 100."}), 400
    except ValueError:
        return jsonify({"error": "radius_km must be a valid number."}), 400

    db = get_db()
    try:
        hazards = get_nearby_hazards(
            db=db,
            latitude=lat,
            longitude=lng,
            landmark_query=landmark,
            radius_km=radius_km,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "hazards": hazards,
            "count": len(hazards),
            "radius_km": radius_km,
            "filter": {
                "lat": lat,
                "lng": lng,
                "landmark": landmark,
            },
        }
    )
