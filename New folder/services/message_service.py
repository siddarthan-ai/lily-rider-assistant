"""Customer delay message generation and mock local delivery service."""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from abc import ABC, abstractmethod
from typing import Optional

from services.expiry_service import now_utc, to_iso_utc
from services.notification_service import create_notification

VALID_MESSAGE_MODES = ("auto_correct", "original")

COMMON_TEXT_CORRECTIONS = {
    "im": "I'm",
    "ill": "I'll",
    "cant": "can't",
    "wont": "won't",
    "dont": "don't",
    "didnt": "didn't",
    "isnt": "isn't",
    "arent": "aren't",
    "teh": "the",
    "becuase": "because",
    "beacuse": "because",
    "recieve": "receive",
    "adress": "address",
    "addres": "address",
    "delivry": "delivery",
    "delivering": "delivering",
    "trafic": "traffic",
    "traffc": "traffic",
    "petorl": "petrol",
    "staton": "station",
    "minut": "minute",
    "minuts": "minutes",
    "mins": "minutes",
    "pls": "please",
    "plz": "please",
    "u": "you",
    "ur": "your",
}


def polish_english_grammar_and_spelling(text: str) -> str:
    """Apply lightweight, faithful spelling and grammar cleanup without inventing facts."""
    cleaned = " ".join((text or "").strip().split())
    if not cleaned:
        return ""

    def _replace_word(match: re.Match) -> str:
        word = match.group(0)
        lowered = word.lower()
        if lowered == "i":
            return "I"
        replacement = COMMON_TEXT_CORRECTIONS.get(lowered)
        if not replacement:
            return word
        if word[0].isupper() and replacement[0].islower():
            return replacement[0].upper() + replacement[1:]
        return replacement

    polished = re.sub(r"\b[a-zA-Z]+\b", _replace_word, cleaned)
    polished = re.sub(r"\s+([,.!?])", r"\1", polished)
    return polished

SIMULATED_DELIVERY_DISCLAIMER = (
    "SIMULATED DELIVERY ONLY: Saved locally for demonstration. "
    "No real WhatsApp message or SMS was sent."
)


class MessageProvider(ABC):
    """Abstract messaging provider interface for future SMS/WhatsApp integration."""

    @abstractmethod
    def send(self, recipient_label: str, message_text: str) -> dict:
        """Send or simulate sending a message to a customer."""


class MockMessagingService(MessageProvider):
    """Local mock messaging service that clearly labels simulated delivery."""

    mode = "SIMULATED_LOCAL"

    def send(self, recipient_label: str, message_text: str) -> dict:
        return {
            "simulated": True,
            "delivery_mode": self.mode,
            "delivery_status": "SIMULATED_DELIVERED",
            "recipient_label": recipient_label,
            "provider_note": SIMULATED_DELIVERY_DISCLAIMER,
        }


def get_messaging_provider(provider_name: str = "mock") -> MessageProvider:
    """Return the active messaging provider (defaults to local simulation)."""
    # Future providers (e.g., WhatsApp Business API / SMS gateway) can be registered here.
    return MockMessagingService()


def generate_customer_message(
    delay_minutes: Optional[int],
    reason: Optional[str] = None,
    rider_platform: Optional[str] = None,
    detected_language: str = "en",
    additional_context: Optional[str] = None,
) -> str:
    """Generate a polite customer message from extracted reason/context and optional ETA."""
    platform_clean = (rider_platform or "").strip()
    has_platform = bool(platform_clean and platform_clean.lower() != "general")

    def format_reason_clause(raw_reason: str, extra_ctx: Optional[str]) -> str:
        polished_reason = polish_english_grammar_and_spelling(raw_reason)
        clause_starters = (
            "my ",
            "i ",
            "i'm ",
            "i'll ",
            "we ",
            "there ",
            "the ",
            "waiting ",
            "entry ",
            "our ",
        )
        if polished_reason.lower().startswith(clause_starters):
            text = f"because {polished_reason}"
        elif re.search(r"\b(?:is|are|was|were|has|have|had|stopped|stuck|closed|blocked|taking)\b", polished_reason.lower()):
            text = f"because {polished_reason}"
        else:
            text = f"due to {polished_reason}"
        if extra_ctx:
            polished_ctx = polish_english_grammar_and_spelling(extra_ctx)
            text = f"{text}, and {polished_ctx}"
        return text

    if delay_minutes is not None:
        sender_prefix = (
            f"Hi! This is your {platform_clean} delivery partner."
            if has_platform
            else "Hi! This is your delivery partner."
        )
        if delay_minutes >= 60 and delay_minutes % 60 == 0:
            hours = delay_minutes // 60
            eta_phrase = f"about {hours} hour" + ("s" if hours > 1 else "")
        else:
            eta_phrase = f"about {delay_minutes} minute" + ("s" if delay_minutes != 1 else "")

        if reason:
            reason_clause = format_reason_clause(reason, additional_context)
            body = f"I am delayed by {eta_phrase} {reason_clause}."
        else:
            body = f"I am running late by {eta_phrase}."
        return f"{sender_prefix} {body} Thank you for your patience."

    # ETA unknown: generate message reflecting actual reason without inventing minutes or unsupported claims
    greeting = (
        f"Hello, this is your {platform_clean} delivery partner. I'm sorry, but I'll be delayed"
        if has_platform
        else "Hello, I'm sorry, but I'll be delayed"
    )
    if reason:
        reason_clause = format_reason_clause(reason, additional_context)
        return f"{greeting} {reason_clause}. Thank you for your patience."

    return f"{greeting}. Thank you for your patience."


def send_customer_update(
    db: sqlite3.Connection,
    raw_command: str,
    generated_message: str,
    delay_minutes: Optional[int] = None,
    reason: Optional[str] = None,
    detected_language: str = "en",
    rider_platform: str = "General",
    customer_label: str = "Current Customer",
    user_confirmed: bool = False,
    provider: Optional[MessageProvider] = None,
    selected_message_mode: str = "auto_correct",
    original_transcript: Optional[str] = None,
    corrected_message: Optional[str] = None,
) -> dict:
    """Persist and simulate delivery of a rider-confirmed customer update."""
    if not user_confirmed:
        raise ValueError(
            "Explicit rider confirmation is required before sending a customer update."
        )

    mode = (selected_message_mode or "auto_correct").strip()
    if mode not in VALID_MESSAGE_MODES:
        raise ValueError(
            f"Unsupported message mode '{selected_message_mode}'. Allowed: {', '.join(VALID_MESSAGE_MODES)}"
        )

    immutable_original = original_transcript if original_transcript is not None else raw_command
    if not isinstance(immutable_original, str) or not immutable_original.strip():
        immutable_original = generated_message

    if mode == "original":
        # Strictly preserve exact original transcript without rewriting or trimming internal formatting
        final_message = immutable_original
    else:
        final_message = (generated_message or "").strip()

    if not isinstance(final_message, str) or not final_message.strip():
        raise ValueError("Final customer message cannot be empty.")

    clean_platform = (rider_platform or "General").strip() or "General"
    clean_customer = (customer_label or "Current Customer").strip() or "Current Customer"

    active_provider = provider or get_messaging_provider()
    delivery_result = active_provider.send(clean_customer, final_message)

    msg_id = f"MSG-{uuid.uuid4().hex[:8].upper()}"
    created_at = to_iso_utc(now_utc())

    db.execute(
        """
        INSERT INTO customer_messages (
            id, raw_command, detected_language, delay_minutes, reason,
            generated_message, rider_platform, customer_label,
            delivery_mode, delivery_status, provider_note, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            msg_id,
            immutable_original,
            detected_language or "en",
            delay_minutes,
            reason,
            final_message,
            clean_platform,
            clean_customer,
            delivery_result["delivery_mode"],
            delivery_result["delivery_status"],
            delivery_result["provider_note"],
            created_at,
        ),
    )

    summary_delay = f"{delay_minutes} min delay" if delay_minutes is not None else "delay update"
    db.execute(
        """
        INSERT INTO activity_history (
            event_type, reference_id, title, summary, metadata_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "customer_update_simulated",
            msg_id,
            f"Customer update simulated ({summary_delay})",
            f"[{clean_platform} · {mode}] {final_message}",
            json.dumps(
                {
                    "message_id": msg_id,
                    "simulated": True,
                    "delivery_mode": delivery_result["delivery_mode"],
                    "delay_minutes": delay_minutes,
                    "detected_language": detected_language,
                    "selected_message_mode": mode,
                    "original_transcript": immutable_original,
                    "corrected_message": corrected_message,
                    "final_message": final_message,
                }
            ),
            created_at,
        ),
    )
    db.commit()

    create_notification(
        db=db,
        category="Customer delivery update status",
        title=f"Simulated customer update sent ({summary_delay})",
        description=(
            f"[{clean_platform} · {mode}] {final_message} "
            "(Simulated local delivery only — no real WhatsApp or SMS was sent.)"
        ),
        source_type="simulated",
        reference_id=msg_id,
        dedup_key=f"customer-msg:{msg_id}",
    )

    return {
        "id": msg_id,
        "raw_command": immutable_original,
        "original_transcript": immutable_original,
        "corrected_message": corrected_message,
        "selected_message_mode": mode,
        "final_message": final_message,
        "detected_language": detected_language,
        "delay_minutes": delay_minutes,
        "reason": reason,
        "generated_message": final_message,
        "rider_platform": clean_platform,
        "customer_label": clean_customer,
        "simulated": delivery_result["simulated"],
        "delivery_mode": delivery_result["delivery_mode"],
        "delivery_status": delivery_result["delivery_status"],
        "provider_note": delivery_result["provider_note"],
        "spoken_confirmation": "Your customer update has been sent in simulation mode.",
        "created_at": created_at,
    }
