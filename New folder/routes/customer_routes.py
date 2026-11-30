"""Customer voice-update parsing and simulated message delivery endpoints."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from database.db import get_db
from services.message_service import (
    VALID_MESSAGE_MODES,
    generate_customer_message,
    send_customer_update,
)
from services.speech_commands import detect_language, get_command_parser

customer_bp = Blueprint("customer", __name__)


@customer_bp.post("/api/customer/parse")
def parse_customer_command():
    """Parse a rider's spoken/typed delay update and prepare message for the chosen mode."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON request body is required."}), 400

    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Field 'text' must be a non-empty string."}), 400

    # Keep the original speech-to-text / typed transcript immutable
    original_transcript = text
    selected_mode = str(payload.get("selected_message_mode") or "auto_correct").strip()
    if selected_mode not in VALID_MESSAGE_MODES:
        return (
            jsonify(
                {
                    "error": f"Invalid selected_message_mode '{selected_mode}'. Allowed: {', '.join(VALID_MESSAGE_MODES)}"
                }
            ),
            400,
        )

    platform = str(payload.get("platform") or "General").strip() or "General"
    override_delay = payload.get("delay_minutes")

    if override_delay is not None:
        try:
            delay_int = int(override_delay)
            if delay_int < 1 or delay_int > 180:
                return (
                    jsonify({"error": "delay_minutes must be between 1 and 180."}),
                    400,
                )
        except (TypeError, ValueError):
            return jsonify({"error": "delay_minutes must be an integer."}), 400

    # Mode B: Send Original Words — bypass message generation & correction completely
    if selected_mode == "original":
        return jsonify(
            {
                "raw_text": original_transcript,
                "original_transcript": original_transcript,
                "corrected_message": None,
                "selected_message_mode": "original",
                "final_message": original_transcript,
                "generated_message": original_transcript,
                "intent": "customer_update",
                "detected_language": detect_language(original_transcript),
                "delay_minutes": None,
                "eta_known": False,
                "reason": None,
                "additional_context": None,
                "needs_clarification": False,
                "clarification_question": None,
                "suggested_delays": [],
                "rider_platform": platform,
                "spoken_prompt": "Original rider message is ready. Please review it before sending.",
                "delivery_disclaimer": (
                    "Preview only. Message will be simulated locally after you tap Confirm & Send."
                ),
            }
        )

    # Mode A: Auto-correct & Professional
    parser = get_command_parser(
        current_app.config.get("AI_PROVIDER", "local"),
        current_app.config.get("AI_API_KEY", ""),
    )
    parsed = parser.parse(original_transcript, mode_hint="customer")

    if override_delay is not None:
        delay_int = int(override_delay)
        parsed.delay_minutes = delay_int
        parsed.eta_known = True
        parsed.required_information = [
            f for f in parsed.required_information if f != "delay_minutes"
        ]
        parsed.needs_clarification = False
        parsed.clarification_question = None

    if parsed.intent == "hazard_report":
        return jsonify(
            {
                **parsed.to_dict(),
                "original_transcript": original_transcript,
                "corrected_message": None,
                "selected_message_mode": "auto_correct",
                "final_message": None,
                "generated_message": None,
                "suggested_delays": [],
                "spoken_prompt": (
                    f"This sounds like a {parsed.hazard_category} hazard report. "
                    "Would you like to switch to Road Hazards?"
                ),
            }
        )

    corrected_message = None
    if parsed.intent == "customer_update" and not parsed.needs_clarification:
        corrected_message = generate_customer_message(
            delay_minutes=parsed.delay_minutes,
            reason=parsed.reason,
            rider_platform=platform,
            detected_language=parsed.detected_language,
            additional_context=parsed.additional_context,
        )

    return jsonify(
        {
            **parsed.to_dict(),
            "rider_platform": platform,
            "original_transcript": original_transcript,
            "corrected_message": corrected_message,
            "selected_message_mode": "auto_correct",
            "final_message": corrected_message,
            "generated_message": corrected_message,
            "suggested_delays": [5, 10, 15, 20, 30]
            if parsed.needs_clarification and parsed.intent == "customer_update"
            else [],
            "spoken_prompt": (
                "Your customer update is ready. Please review it before sending."
                if corrected_message
                else parsed.clarification_question
            ),
            "delivery_disclaimer": (
                "Preview only. Message will be simulated locally after you tap Confirm & Send."
            ),
        }
    )


@customer_bp.post("/api/customer/send")
def send_customer_message():
    """Simulate delivery of a rider-confirmed customer update message."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON request body is required."}), 400

    selected_mode = str(payload.get("selected_message_mode") or "auto_correct").strip()
    if selected_mode not in VALID_MESSAGE_MODES:
        return (
            jsonify(
                {
                    "error": f"Invalid selected_message_mode '{selected_mode}'. Allowed: {', '.join(VALID_MESSAGE_MODES)}"
                }
            ),
            400,
        )

    original_transcript = payload.get("original_transcript")
    if original_transcript is None:
        original_transcript = payload.get("raw_command")

    final_message = payload.get("final_message")
    if final_message is None:
        final_message = payload.get("generated_message")

    if selected_mode == "original":
        if not isinstance(original_transcript, str) or not original_transcript.strip():
            return (
                jsonify({"error": "Field 'original_transcript' must be a non-empty string in original mode."}),
                400,
            )
        final_message = original_transcript
    elif not isinstance(final_message, str) or not final_message.strip():
        return (
            jsonify({"error": "Field 'final_message' or 'generated_message' must be a non-empty string."}),
            400,
        )

    user_confirmed = payload.get("user_confirmed")
    if user_confirmed is not True:
        return (
            jsonify(
                {
                    "error": (
                        "Rider confirmation is required ('user_confirmed': true) "
                        "before sending a customer update."
                    )
                }
            ),
            400,
        )

    delay_minutes = payload.get("delay_minutes")
    if delay_minutes is not None:
        try:
            delay_minutes = int(delay_minutes)
            if delay_minutes < 1 or delay_minutes > 180:
                return (
                    jsonify({"error": "delay_minutes must be between 1 and 180."}),
                    400,
                )
        except (TypeError, ValueError):
            return jsonify({"error": "delay_minutes must be a valid integer."}), 400

    db = get_db()
    try:
        record = send_customer_update(
            db=db,
            raw_command=str(original_transcript or final_message),
            generated_message=final_message,
            delay_minutes=delay_minutes,
            reason=payload.get("reason"),
            detected_language=str(payload.get("detected_language") or "en"),
            rider_platform=str(payload.get("rider_platform") or "General"),
            customer_label=str(payload.get("customer_label") or "Current Customer"),
            user_confirmed=True,
            selected_message_mode=selected_mode,
            original_transcript=original_transcript,
            corrected_message=payload.get("corrected_message"),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(record), 201
