"""
Central configuration for NeighborGrid (Davangere, Karnataka).
Single source of truth for map center, service-area bounding box, and localities.

AI Citation (CS50x Final Project): Davangere locality coordinate table and bounding-box helper
organized with assistance from Google Antigravity / Gemini.
"""

DEFAULT_CITY = "Davangere, Karnataka"

DEFAULT_CENTER = {
    "lat": 14.4644,
    "lng": 75.9218,
    "zoom": 13,
}

# Service-area bounding box for Davangere (approx. 14.35 to 14.58 N, 75.82 to 76.02 E)
SERVICE_BOUNDS = {
    "min_lat": 14.35,
    "max_lat": 14.58,
    "min_lng": 75.82,
    "max_lng": 76.02,
}

DAVANGERE_LOCALITIES = [
    {"name": "Vidyanagar, Davangere", "lat": 14.4535, "lng": 75.9180},
    {"name": "MCC A Block, Davangere", "lat": 14.4670, "lng": 75.9220},
    {"name": "MCC B Block, Davangere", "lat": 14.4695, "lng": 75.9245},
    {"name": "PJ Extension, Davangere", "lat": 14.4645, "lng": 75.9280},
    {"name": "SS Layout, Davangere", "lat": 14.4480, "lng": 75.9150},
    {"name": "KTJ Nagar, Davangere", "lat": 14.4590, "lng": 75.9100},
    {"name": "Jayadeva Circle, Davangere", "lat": 14.4630, "lng": 75.9260},
    {"name": "Anjaneya Badavane, Davangere", "lat": 14.4720, "lng": 75.9310},
    {"name": "Nittuvalli, Davangere", "lat": 14.4750, "lng": 75.9120},
    {"name": "Shamanur Road, Davangere", "lat": 14.4510, "lng": 75.9050},
]


def is_within_service_area(lat, lng):
    """Return True if (lat, lng) falls within the Davangere service-area bounding box."""
    if lat is None or lng is None:
        return False
    return (
        SERVICE_BOUNDS["min_lat"] <= lat <= SERVICE_BOUNDS["max_lat"]
        and SERVICE_BOUNDS["min_lng"] <= lng <= SERVICE_BOUNDS["max_lng"]
    )
