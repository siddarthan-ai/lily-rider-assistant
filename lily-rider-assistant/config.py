"""Configuration module for LILY application."""

from __future__ import annotations

import os
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    """Default configuration with zero external API keys required."""

    APP_NAME = "LILY"
    TAGLINE = "Your Voice. Your Road. Your Safety."
    HOST = os.getenv("LILY_HOST", "0.0.0.0")
    PORT = int(os.getenv("LILY_PORT", "5000"))
    DEBUG = os.getenv("LILY_DEBUG", "false").lower() == "true"

    DATABASE_PATH = os.getenv(
        "LILY_DB_PATH", os.path.join(BASE_DIR, "data", "lily.db")
    )

    DEFAULT_HAZARD_EXPIRY_HOURS = int(os.getenv("LILY_HAZARD_EXPIRY_HOURS", "4"))
    MIN_HAZARD_EXPIRY_HOURS = 1
    MAX_HAZARD_EXPIRY_HOURS = 48
    DEFAULT_NEARBY_RADIUS_KM = float(os.getenv("LILY_NEARBY_RADIUS_KM", "5.0"))

    AI_PROVIDER = os.getenv("LILY_AI_PROVIDER", "local")
    AI_API_KEY = os.getenv("LILY_AI_API_KEY", "")
    MESSAGING_PROVIDER = os.getenv("LILY_MESSAGING_PROVIDER", "mock")
