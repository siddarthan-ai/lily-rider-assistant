"""Geolocation validation, distance calculation, and landmark fallback helpers."""

from __future__ import annotations

import math
from typing import Any, Optional, Tuple


def validate_coordinates(
    latitude: Any, longitude: Any
) -> Tuple[Optional[float], Optional[float]]:
    """Validate optional GPS coordinates without ever inventing missing values."""
    lat_missing = latitude is None or str(latitude).strip() == ""
    lng_missing = longitude is None or str(longitude).strip() == ""

    if lat_missing and lng_missing:
        return None, None
    if lat_missing != lng_missing:
        raise ValueError(
            "Both latitude and longitude are required when providing GPS coordinates."
        )

    try:
        lat_val = float(latitude)
        lng_val = float(longitude)
    except (TypeError, ValueError) as exc:
        raise ValueError("Latitude and longitude must be valid numbers.") from exc

    if math.isnan(lat_val) or math.isinf(lat_val) or math.isnan(lng_val) or math.isinf(lng_val):
        raise ValueError("Latitude and longitude must be finite numbers.")

    if not (-90.0 <= lat_val <= 90.0):
        raise ValueError("Latitude must be between -90 and 90 degrees.")
    if not (-180.0 <= lng_val <= 180.0):
        raise ValueError("Longitude must be between -180 and 180 degrees.")

    return round(lat_val, 6), round(lng_val, 6)


def haversine_distance_km(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    """Compute great-circle distance in kilometers between two GPS coordinates."""
    earth_radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(earth_radius_km * c, 2)


def format_location_summary(
    latitude: Optional[float],
    longitude: Optional[float],
    landmark: Optional[str],
) -> str:
    """Format a safe human-readable location label from landmark and/or GPS."""
    clean_landmark = (landmark or "").strip()
    has_gps = latitude is not None and longitude is not None
    if clean_landmark and has_gps:
        return f"{clean_landmark} ({latitude:.4f}, {longitude:.4f})"
    if clean_landmark:
        return clean_landmark
    if has_gps:
        return f"GPS ({latitude:.4f}, {longitude:.4f})"
    return "Location not specified"
