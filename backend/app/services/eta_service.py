"""Real Haversine delivery ETA calculation — never fabricates estimates."""

from __future__ import annotations

import math

EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in kilometers between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)

    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_KM * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def estimate_delivery_eta(
    *,
    prep_minutes: int | None,
    rest_lat: float | None,
    rest_lng: float | None,
    user_lat: float | None,
    user_lng: float | None,
    avg_speed_kmh: float = 22.0,
    pickup_buffer_minutes: int = 5,
) -> tuple[int | None, str]:
    """Compute delivery ETA as prep_minutes + travel time + pickup buffer.

    Returns (None, reason) when any required input is missing so we never fabricate an ETA.
    """
    if prep_minutes is None:
        return None, "Unavailable: restaurant dish prep_minutes is missing."

    if rest_lat is None or rest_lng is None:
        return None, "Unavailable: restaurant coordinates are missing."

    if user_lat is None or user_lng is None:
        return (
            None,
            f"Unavailable: add a delivery address with coordinates to estimate travel time (prep time alone is {prep_minutes} min).",
        )

    distance_km = haversine_km(rest_lat, rest_lng, user_lat, user_lng)
    # Apply a 1.25x road-routing factor over straight-line distance.
    road_km = distance_km * 1.25
    travel_minutes = max(1, math.ceil((road_km / max(avg_speed_kmh, 1.0)) * 60.0))
    total_eta = prep_minutes + travel_minutes + pickup_buffer_minutes
    basis = (
        f"prep({prep_minutes}m) + travel({travel_minutes}m for ~{road_km:.1f} km road dist "
        f"at {avg_speed_kmh:.0f} km/h) + pickup({pickup_buffer_minutes}m)"
    )
    return total_eta, basis
