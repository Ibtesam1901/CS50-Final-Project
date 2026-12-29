"""
Liveness and readiness healthcheck blueprint.

AI Citation (CS50x Final Project): Readiness healthcheck blueprint assisted by Google Antigravity / Gemini.
"""

import time
from flask import Blueprint, jsonify
from extensions import db

health_bp = Blueprint("health_bp", __name__)


@health_bp.route("/health")
def health():
    """Lightweight 200 OK endpoint for Render uptime pingers to prevent sleep."""
    return jsonify({"status": "healthy", "service": "NeighborGrid", "uptime": "active"}), 200


@health_bp.route("/healthz")
def healthz():
    """Readiness healthcheck verifying database connectivity and round-trip latency."""
    t0 = time.perf_counter()
    try:
        db.execute("SELECT 1 AS ok")
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return jsonify({"status": "ok", "db": "connected", "db_latency_ms": latency_ms}), 200
    except Exception:
        return jsonify({"status": "error", "db": "unavailable"}), 503
