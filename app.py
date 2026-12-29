# AI Citation (CS50x Final Project): Core design and product logic by Syed Hassan Ibtesam.
# Refactoring, security hardening (CSP nonces, lockouts, recovery codes, HMAC bans),
# PostgreSQL compatibility fixes, and test coverage assisted by Google Antigravity / Gemini.

import os
import re
import math
import secrets
import time
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import Flask, flash, redirect, render_template, request, session, jsonify, abort, g
from werkzeug.security import check_password_hash, generate_password_hash
from init_db import init_db
from extensions import db
from blueprints.health import health_bp
from logging_config import configure_observability
from config import DEFAULT_CITY, DEFAULT_CENTER, SERVICE_BOUNDS, DAVANGERE_LOCALITIES, is_within_service_area
from helpers import (
    apology, login_required, admin_required, check_commercial_content,
    check_private_address, is_safe_url, jitter_coordinate,
    USERNAME_REGEX, EMAIL_REGEX, is_owner_or_admin,
    normalize_email, normalize_phone, hmac_identifier,
    generate_recovery_codes, validate_password_strength,
)

# Initialize rate limiting gracefully
try:
    from flask_limiter import Limiter
    from flask_limiter.util import get_remote_address
    HAS_LIMITER = True
except ImportError:
    HAS_LIMITER = False

# Ensure database and schema migrations are applied on start
init_db()

# Configure application
app = Flask(__name__)
configure_observability(app)
app.register_blueprint(health_bp)

# Production-grade secret key configuration
IS_PRODUCTION = bool(os.environ.get("FLASK_ENV") == "production" or os.environ.get("RENDER"))
env_secret = os.environ.get("SECRET_KEY")
if IS_PRODUCTION and not env_secret:
    raise RuntimeError("SECRET_KEY environment variable is required in production")
app.secret_key = env_secret or secrets.token_hex(32)

# Cookie & session security settings
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
if IS_PRODUCTION:
    app.config["SESSION_COOKIE_SECURE"] = True

# Rate limiting setup (uses RATELIMIT_STORAGE_URI / REDIS_URL when configured)
_LIMITER_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI") or os.environ.get("REDIS_URL") or "memory://"
if _LIMITER_STORAGE_URI == "memory://":
    app.logger.warning(
        "Rate limiter using in-memory storage (memory://); rate-limit counters will reset on restart. "
        "Set RATELIMIT_STORAGE_URI or REDIS_URL in production."
    )
if HAS_LIMITER:
    limiter = Limiter(
        get_remote_address,
        app=app,
        default_limits=["300 per hour", "60 per minute"],
        storage_uri=_LIMITER_STORAGE_URI,
    )
else:
    class DummyLimiter:
        def limit(self, *args, **kwargs):
            def decorator(f):
                return f
            return decorator
    limiter = DummyLimiter()

# Cache-busting asset version (Render commit SHA or CSS mtime)
def _compute_asset_version():
    sha = os.environ.get("RENDER_GIT_COMMIT", "").strip()
    if sha:
        return sha[:8]
    try:
        return str(int(os.path.getmtime(os.path.join(app.root_path, "static", "css", "theme.css"))))
    except OSError:
        return "1"

ASSET_VERSION = _compute_asset_version()

# Ensure responses aren't cached for HTML, allow caching for versioned static assets,
# and attach standard OWASP security headers (strict CSP with per-request nonce, no unsafe-inline scripts).
def _build_csp_policy(nonce):
    return (
        "default-src 'self'; "
        f"script-src 'self' 'nonce-{nonce}' https://cdn.jsdelivr.net https://unpkg.com; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com https://cdnjs.cloudflare.com https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com data:; "
        "img-src 'self' data: https://*.tile.openstreetmap.org https://unpkg.com; "
        "connect-src 'self' https://nominatim.openstreetmap.org; "
        "object-src 'none'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )


@app.after_request
def after_request(response):
    if request.path.startswith("/static/") and request.args.get("v"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    else:
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Expires"] = 0
        response.headers["Pragma"] = "no-cache"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    nonce = getattr(g, "csp_nonce", "")
    response.headers.setdefault("Content-Security-Policy", _build_csp_policy(nonce))
    if IS_PRODUCTION and request.is_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response

# Shared database instance imported from extensions.py
if os.environ.get("AUTO_SEED_DEMO", "1") == "1" and not os.environ.get("PYTEST_CURRENT_TEST"):
    try:
        from seed import seed_demo_if_empty
        seed_demo_if_empty(db)
    except Exception as _seed_exc:
        app.logger.warning("Demo auto-seed skipped: %s", _seed_exc)

# Haversine distance formula (in Kilometers) for real-time proximity sorting
def haversine_km(lat1, lon1, lat2, lon2):
    if None in (lat1, lon1, lat2, lon2):
        return None
    R = 6371.0 # Earth's radius in km
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(R * c, 2)

# CSRF helper generator & stale-session guard
@app.before_request
def ensure_csrf_token_and_valid_session():
    g.csp_nonce = secrets.token_urlsafe(16)
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)

    uid = session.get("user_id")
    if uid and not request.path.startswith("/static/") and request.endpoint not in ("health_bp.health", "health_bp.healthz", "logout"):
        rows = db.execute("SELECT id, is_banned, session_version, must_change_password FROM users WHERE id = ?", uid)
        if not rows or rows[0].get("is_banned") or (rows[0].get("session_version") or 1) != (session.get("session_version") or 1):
            session.clear()
            if request.path.startswith("/api/"):
                return jsonify({"error": "Session expired", "action": "stop_polling"}), 401
            flash("Your session expired. Please log in again.", "info")
            return redirect("/login")
        if rows[0].get("must_change_password") and request.endpoint not in ("profile_edit", "recovery_codes_view") and not request.path.startswith("/api/"):
            flash("An administrator reset your password. Please set a new password before continuing.", "warning")
            return redirect("/profile/edit#change-password")


def verify_csrf():
    token = (
        request.form.get("csrf_token") 
        or request.headers.get("X-CSRFToken") 
        or (request.is_json and request.get_json(silent=True) and request.get_json(silent=True).get("csrf_token"))
    )
    if not token or token != session.get("csrf_token"):
        return False
    return True

# Context processor for global unread notifications count
@app.context_processor
def inject_notifications():
    base_ctx = {
        "unread_notifications_count": 0,
        "DEFAULT_CENTER": DEFAULT_CENTER,
        "SERVICE_BOUNDS": SERVICE_BOUNDS,
        "DAVANGERE_LOCALITIES": DAVANGERE_LOCALITIES,
        "DEFAULT_CITY": DEFAULT_CITY,
        "ASSET_VERSION": ASSET_VERSION,
        "csp_nonce": getattr(g, "csp_nonce", ""),
        "needs_recovery_codes": False,
    }
    user_id = session.get("user_id")
    if not user_id:
        rec_rows = db.execute("SELECT COUNT(id) AS count FROM recovery_codes WHERE user_id = ? AND used_at IS NULL", user_id)
        base_ctx["needs_recovery_codes"] = (rec_rows[0]["count"] == 0) if rec_rows else False
        return base_ctx
    try:
        # Pending incoming responses to user's posts
        inc = db.execute(
            """SELECT COUNT(m.id) AS count 
               FROM matches m 
               JOIN posts p ON p.id = m.post_id 
               WHERE p.user_id = ? AND m.status = 'pending'""",
            user_id
        )
        # Unread in-app messages received
        msgs = db.execute(
            """SELECT COUNT(id) AS count 
               FROM messages 
               WHERE receiver_id = ? AND is_read = 0""",
            user_id
        )
        total = (inc[0]["count"] if inc else 0) + (msgs[0]["count"] if msgs else 0)
        return {
            "unread_notifications_count": total,
            "DEFAULT_CENTER": DEFAULT_CENTER,
            "SERVICE_BOUNDS": SERVICE_BOUNDS,
            "DAVANGERE_LOCALITIES": DAVANGERE_LOCALITIES,
            "DEFAULT_CITY": DEFAULT_CITY,
        }
    except Exception:
        return {
            "unread_notifications_count": 0,
            "DEFAULT_CENTER": DEFAULT_CENTER,
            "SERVICE_BOUNDS": SERVICE_BOUNDS,
            "DAVANGERE_LOCALITIES": DAVANGERE_LOCALITIES,
            "DEFAULT_CITY": DEFAULT_CITY,
        }


# Healthcheck routes (/health, /healthz) registered via blueprints.health.health_bp


# ==============================================================================
# FEED & CORE PAGES
# ==============================================================================
def _render_feed():
    """Shared helper to build and render the live mutual-aid feed."""
    user_id = session.get("user_id")

    # Real-time coordinates from session or database
    user_lat = session.get("user_lat")
    user_lng = session.get("user_lng")
    user_loc_name = session.get("user_loc_name") or session.get("neighborhood")

    # If logged in without coordinates in session, check user record in db
    if user_id and (user_lat is None or user_lng is None):
        user_rows = db.execute("SELECT latitude, longitude, neighborhood FROM users WHERE id = ?", user_id)
        if user_rows and user_rows[0].get("latitude") and user_rows[0].get("longitude"):
            user_lat = user_rows[0]["latitude"]
            user_lng = user_rows[0]["longitude"]
            session["user_lat"] = user_lat
            session["user_lng"] = user_lng
            session["has_location"] = True
            if not user_loc_name:
                user_loc_name = user_rows[0].get("neighborhood")

    # Query active, visible, non-expired posts (Open posts older than 14 days auto-expire from feed)
    raw_posts = db.execute(
        """SELECT p.id, p.title, p.description, p.post_type, p.urgency, p.created_at,
                  p.category_id, p.location_details, p.latitude, p.longitude, p.neighborhood,
                  c.name AS category, c.icon AS category_icon, u.username
           FROM posts p
           JOIN users u ON u.id = p.user_id
           JOIN categories c ON c.id = p.category_id
           WHERE p.status = 'open'
             AND p.is_hidden = 0
             AND p.is_flagged = 0
             AND (p.expires_at IS NULL OR p.expires_at > CURRENT_TIMESTAMP)
             AND (p.created_at >= datetime('now', '-14 days'))
           ORDER BY (p.urgency = 'urgent') DESC, p.created_at DESC"""
    )

    posts = []
    for p in raw_posts:
        p_dict = dict(p)
        p_dict["latitude"] = jitter_coordinate(p_dict.get("latitude"))
        p_dict["longitude"] = jitter_coordinate(p_dict.get("longitude"))

        if user_lat is not None and user_lng is not None and p_dict.get("latitude") and p_dict.get("longitude"):
            p_dict["distance_km"] = haversine_km(user_lat, user_lng, p_dict["latitude"], p_dict["longitude"])
        else:
            p_dict["distance_km"] = None
        posts.append(p_dict)

    if user_lat is not None and user_lng is not None:
        posts.sort(key=lambda x: (
            0 if x.get("urgency") == "urgent" else 1,
            x["distance_km"] if x["distance_km"] is not None else 999999
        ))

    impact_rows = db.execute("SELECT COUNT(*) AS count FROM posts WHERE status = 'completed'")
    impact_count = impact_rows[0]["count"] if impact_rows else 0

    recently_completed = db.execute(
        """SELECT p.title, p.post_type, p.neighborhood, p.completed_at, c.name AS category, c.icon AS category_icon
           FROM posts p
           JOIN categories c ON c.id = p.category_id
           WHERE p.status = 'completed' AND p.is_hidden = 0
           ORDER BY p.completed_at DESC LIMIT 4"""
    )

    categories = db.execute("SELECT id, name, icon FROM categories ORDER BY name ASC")

    return render_template(
        "index.html",
        posts=posts,
        categories=categories,
        impact_count=impact_count,
        recently_completed=recently_completed,
        user_loc_name=user_loc_name,
        user_lat=user_lat,
        user_lng=user_lng,
        has_real_coords=bool(user_lat and user_lng)
    )


@app.route("/")
def index():
    """Public landing page for logged-out visitors; live feed for logged-in neighbours."""
    if session.get("user_id"):
        return _render_feed()

    user_rows = db.execute("SELECT COUNT(*) AS cnt FROM users WHERE is_banned = 0")
    user_count = user_rows[0]["cnt"] if user_rows else 0

    impact_rows = db.execute("SELECT COUNT(*) AS cnt FROM posts WHERE status = 'completed'")
    impact_count = impact_rows[0]["cnt"] if impact_rows else 0

    latest_posts = db.execute(
        """SELECT p.id, p.title, p.description, p.post_type, p.urgency, p.created_at,
                  p.neighborhood, c.name AS category, c.icon AS category_icon, u.username
           FROM posts p
           JOIN users u ON u.id = p.user_id
           JOIN categories c ON c.id = p.category_id
           WHERE p.status = 'open'
             AND p.is_hidden = 0
             AND p.is_flagged = 0
             AND (p.expires_at IS NULL OR p.expires_at > CURRENT_TIMESTAMP)
             AND (p.created_at >= datetime('now', '-14 days'))
           ORDER BY p.created_at DESC LIMIT 4"""
    )

    return render_template(
        "landing.html",
        user_count=user_count,
        impact_count=impact_count,
        locality_count=len(DAVANGERE_LOCALITIES),
        latest_posts=latest_posts,
    )


@app.route("/feed")
def feed_view():
    """Full interactive community feed route (accessible logged-in or logged-out)."""
    return _render_feed()


@app.route("/map")
def map_view():
    """Dedicated full-height interactive Leaflet map page for Davangere."""
    categories = db.execute("SELECT id, name, icon FROM categories ORDER BY name ASC")
    user_lat = session.get("user_lat")
    user_lng = session.get("user_lng")
    return render_template(
        "map.html",
        categories=categories,
        user_lat=user_lat,
        user_lng=user_lng,
    )


@app.route("/api/user/location", methods=["POST"])
def update_user_location():
    """Production endpoint: Update user's live detected latitude, longitude, and reverse-geocoded locality"""
    if not verify_csrf():
        return jsonify({"error": "Invalid CSRF token"}), 400

    data = request.get_json() or {}
    try:
        lat = float(data.get("latitude"))
        lng = float(data.get("longitude"))
        # Range validation
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
            return jsonify({"error": "Coordinates out of bounds"}), 400
        if not is_within_service_area(lat, lng):
            return jsonify({"error": "NeighborGrid currently serves Davangere, Karnataka only. Please select a Davangere locality."}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid GPS coordinates"}), 400

    locality_name = data.get("locality_name") or data.get("city") or "Your Current Location"

    session["user_lat"] = lat
    session["user_lng"] = lng
    session["user_loc_name"] = locality_name
    session["has_location"] = True

    # If user is logged in, persist to database
    if session.get("user_id"):
        db.execute(
            """UPDATE users 
               SET latitude = ?, longitude = ?, neighborhood = COALESCE(?, neighborhood) 
               WHERE id = ?""",
            lat, lng, locality_name if locality_name != "Your Current Location" else None, session["user_id"]
        )

    return jsonify({
        "status": "success", 
        "latitude": lat, 
        "longitude": lng, 
        "locality": locality_name
    })


@app.route("/api/posts")
def api_posts():
    """
    Production GeoJSON-style endpoint: returns posts sorted by real-time distance,
    radius filtering, and multi-parameter query filtering with coordinate privacy jitter.
    """
    query = request.args.get("q", "").strip()
    post_type = request.args.get("type", "all")
    category_id = request.args.get("category", "all")
    radius_km = request.args.get("radius", type=float)
    sort_by = request.args.get("sort", "nearest") # nearest, newest, urgent

    # Caller's coordinates
    caller_lat = request.args.get("lat", type=float) or session.get("user_lat")
    caller_lng = request.args.get("lng", type=float) or session.get("user_lng")
    neighborhood = request.args.get("neighborhood")

    sql = """
        SELECT p.id, p.title, p.description, p.post_type, p.urgency, p.created_at,
               p.category_id, p.location_details, p.latitude, p.longitude, p.neighborhood,
               c.name AS category, c.icon AS category_icon, u.username
        FROM posts p
        JOIN users u ON u.id = p.user_id
        JOIN categories c ON c.id = p.category_id
        WHERE p.status = 'open'
          AND p.is_hidden = 0
          AND p.is_flagged = 0
          AND (p.expires_at IS NULL OR p.expires_at > CURRENT_TIMESTAMP)
          AND (p.created_at >= datetime('now', '-14 days'))
    """
    params = []

    if neighborhood:
        sql += " AND p.neighborhood = ?"
        params.append(neighborhood)

    if post_type in ["request", "offer"]:
        sql += " AND p.post_type = ?"
        params.append(post_type)

    if category_id and category_id != "all":
        sql += " AND p.category_id = ?"
        params.append(category_id)

    if query:
        sql += " AND (p.title LIKE ? OR p.description LIKE ? OR p.location_details LIKE ? OR p.neighborhood LIKE ?)"
        keyword = f"%{query}%"
        params.extend([keyword, keyword, keyword, keyword])

    raw_rows = db.execute(sql, *params)
    results = []

    for r in raw_rows:
        row_dict = dict(r)
        # Apply coordinate privacy jitter
        row_dict["latitude"] = jitter_coordinate(row_dict.get("latitude"))
        row_dict["longitude"] = jitter_coordinate(row_dict.get("longitude"))

        if caller_lat is not None and caller_lng is not None and row_dict.get("latitude") and row_dict.get("longitude"):
            dist = haversine_km(caller_lat, caller_lng, row_dict["latitude"], row_dict["longitude"])
            row_dict["distance_km"] = dist
        else:
            row_dict["distance_km"] = None

        # Filter by radius if requested and distance known
        if radius_km and row_dict["distance_km"] is not None:
            if row_dict["distance_km"] > radius_km:
                continue

        results.append(row_dict)

    # Sorting
    if sort_by == "newest":
        results.sort(key=lambda x: x["created_at"], reverse=True)
    elif sort_by == "urgent":
        results.sort(key=lambda x: (0 if x.get("urgency") == "urgent" else 1, x["created_at"]), reverse=False)
    else: # nearest default
        if caller_lat is not None and caller_lng is not None:
            results.sort(key=lambda x: (
                0 if x.get("urgency") == "urgent" else 1,
                x["distance_km"] if x["distance_km"] is not None else 999999
            ))

    return jsonify(results)


@app.route("/api/posts/updates")
@limiter.limit("60 per minute")
def api_posts_updates():
    """
    Live Polling Endpoint (Part A1):
    Returns posts created or changed (status change, etc.) since a given ISO timestamp,
    along with IDs of deleted/expired/hidden posts, strictly honoring coordinate jitter and privacy.
    Supports If-Modified-Since / 304 to minimize bandwidth.
    """
    since = request.args.get("since", "").strip()
    caller_lat = request.args.get("lat", type=float) or session.get("user_lat")
    caller_lng = request.args.get("lng", type=float) or session.get("user_lng")

    # If no timestamp provided, default to last 30 seconds
    if not since:
        since_clause = "datetime('now', '-30 seconds')"
        since_param = None
    else:
        since_clause = "?"
        since_param = since

    # 1. Fetch updated/new open posts
    query_params = []
    if since_param:
        query_sql = f"""
            SELECT p.id, p.title, p.description, p.post_type, p.urgency, p.created_at, p.updated_at,
                   p.category_id, p.location_details, p.latitude, p.longitude, p.neighborhood, p.status,
                   c.name AS category, c.icon AS category_icon, u.username
            FROM posts p
            JOIN users u ON u.id = p.user_id
            JOIN categories c ON c.id = p.category_id
            WHERE p.status = 'open'
              AND p.is_hidden = 0
              AND p.is_flagged = 0
              AND (p.expires_at IS NULL OR p.expires_at > CURRENT_TIMESTAMP)
              AND (p.created_at >= datetime('now', '-14 days'))
              AND (p.updated_at > {since_clause} OR p.created_at > {since_clause})
            ORDER BY p.updated_at DESC
        """
        query_params = [since_param, since_param]
    else:
        query_sql = f"""
            SELECT p.id, p.title, p.description, p.post_type, p.urgency, p.created_at, p.updated_at,
                   p.category_id, p.location_details, p.latitude, p.longitude, p.neighborhood, p.status,
                   c.name AS category, c.icon AS category_icon, u.username
            FROM posts p
            JOIN users u ON u.id = p.user_id
            JOIN categories c ON c.id = p.category_id
            WHERE p.status = 'open'
              AND p.is_hidden = 0
              AND p.is_flagged = 0
              AND (p.expires_at IS NULL OR p.expires_at > CURRENT_TIMESTAMP)
              AND (p.created_at >= datetime('now', '-14 days'))
              AND (p.updated_at > {since_clause} OR p.created_at > {since_clause})
            ORDER BY p.updated_at DESC
        """

    updated_rows = db.execute(query_sql, *query_params)
    posts = []
    for r in updated_rows:
        row = dict(r)
        row["latitude"] = jitter_coordinate(row.get("latitude"))
        row["longitude"] = jitter_coordinate(row.get("longitude"))
        if caller_lat is not None and caller_lng is not None and row.get("latitude") and row.get("longitude"):
            row["distance_km"] = haversine_km(caller_lat, caller_lng, row["latitude"], row["longitude"])
        else:
            row["distance_km"] = None
        posts.append(row)

    # 2. Fetch IDs of posts that were recently cancelled, completed, hidden, or expired since `since`
    status_changed_params = []
    if since_param:
        status_sql = f"""
            SELECT id, status, is_hidden
            FROM posts
            WHERE (updated_at > {since_clause} OR completed_at > {since_clause})
              AND (status != 'open' OR is_hidden = 1 OR is_flagged = 1 OR created_at < datetime('now', '-14 days'))
        """
        status_changed_params = [since_param, since_param]
    else:
        status_sql = f"""
            SELECT id, status, is_hidden
            FROM posts
            WHERE (updated_at > {since_clause} OR completed_at > {since_clause})
              AND (status != 'open' OR is_hidden = 1 OR is_flagged = 1 OR created_at < datetime('now', '-14 days'))
        """
    status_rows = db.execute(status_sql, *status_changed_params)
    removed_ids = [r["id"] for r in status_rows]

    # 3. Overall impact count
    impact = db.execute("SELECT COUNT(*) AS count FROM posts WHERE status = 'completed'")
    impact_count = impact[0]["count"] if impact else 0

    # Current timestamp for next client poll cursor
    now_cursor = db.execute("SELECT datetime('now') AS cur")[0]["cur"]

    return jsonify({
        "status": "ok",
        "posts": posts,
        "removed_ids": removed_ids,
        "impact_count": impact_count,
        "cursor": now_cursor
    })


@app.route("/api/notifications/summary")
@limiter.limit("60 per minute")
def api_notifications_summary():
    """
    Live Polling Endpoint (Part A3):
    Returns counts for unread offers on user's posts, status changes, unread messages,
    and recent activity summary.
    Returns 401 if not authenticated so client pauses polling gracefully.
    """
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Unauthorized", "action": "stop_polling"}), 401

    try:
        # Pending incoming responses on user's posts
        inc = db.execute(
            """SELECT COUNT(m.id) AS count 
               FROM matches m 
               JOIN posts p ON p.id = m.post_id 
               WHERE p.user_id = ? AND m.status = 'pending'""",
            user_id
        )
        # Unread messages
        msgs = db.execute(
            "SELECT COUNT(id) AS count FROM messages WHERE receiver_id = ? AND is_read = 0",
            user_id
        )
        # Offers accepted or declined by other owners where user was responder
        accepted = db.execute(
            """SELECT COUNT(m.id) AS count 
               FROM matches m 
               WHERE m.responder_id = ? AND m.status = 'accepted'""",
            user_id
        )
        # Total unread
        unread_offers = inc[0]["count"] if inc else 0
        unread_msgs = msgs[0]["count"] if msgs else 0
        accepted_count = accepted[0]["count"] if accepted else 0
        total = unread_offers + unread_msgs

        # Latest unread message sender for toast notification
        latest_msg = db.execute(
            """SELECT m.content, u.username AS sender_username, m.post_id
               FROM messages m
               JOIN users u ON u.id = m.sender_id
               WHERE m.receiver_id = ? AND m.is_read = 0
               ORDER BY m.created_at DESC LIMIT 1""",
            user_id
        )
        toast = None
        if latest_msg:
            toast = {
                "sender": latest_msg[0]["sender_username"],
                "content": latest_msg[0]["content"][:60],
                "post_id": latest_msg[0]["post_id"]
            }

        return jsonify({
            "status": "ok",
            "total_unread": total,
            "unread_offers": unread_offers,
            "unread_messages": unread_msgs,
            "accepted_matches": accepted_count,
            "toast": toast
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/threads/<int:post_id>/messages")
@login_required
@limiter.limit("60 per minute")
def api_thread_messages(post_id):
    """
    Live Polling Endpoint (Part A2):
    Returns new messages in this thread strictly for authorized participants.
    Supports ?after=<last_message_id> to return only new entries.
    Marks newly received messages as read and sets read_at timestamp.
    """
    user_id = session.get("user_id")
    post_rows = db.execute("SELECT * FROM posts WHERE id = ?", post_id)
    if not post_rows:
        return jsonify({"error": "Post not found"}), 404
    post = post_rows[0]

    acc_rows = db.execute("SELECT * FROM matches WHERE post_id = ? AND status = 'accepted'", post_id)
    if not acc_rows:
        return jsonify({"error": "Chat only active on accepted matches"}), 403

    accepted_match = acc_rows[0]
    if user_id != post["user_id"] and user_id != accepted_match["responder_id"]:
        return jsonify({"error": "Unauthorized participant"}), 403

    after_id = request.args.get("after", type=int) or 0

    messages = db.execute(
        """SELECT m.id, m.post_id, m.sender_id, m.receiver_id, m.content, m.is_read, m.read_at, m.created_at,
                  u.username AS sender_username
           FROM messages m
           JOIN users u ON u.id = m.sender_id
           WHERE m.post_id = ? AND m.id > ?
           ORDER BY m.id ASC""",
        post_id, after_id
    )

    # Mark incoming messages to this user as read
    db.execute(
        "UPDATE messages SET is_read = 1, read_at = CURRENT_TIMESTAMP WHERE post_id = ? AND receiver_id = ? AND is_read = 0",
        post_id, user_id
    )

    # Check if the other person has read our messages
    last_sent_read = db.execute(
        "SELECT id, read_at FROM messages WHERE post_id = ? AND sender_id = ? AND is_read = 1 ORDER BY id DESC LIMIT 1",
        post_id, user_id
    )
    last_read_id = last_sent_read[0]["id"] if last_sent_read else None
    last_read_time = last_sent_read[0]["read_at"] if last_sent_read else None

    # Also return current post lifecycle status so the post page updates live if completed
    return jsonify({
        "status": "ok",
        "messages": [dict(m) for m in messages],
        "post_status": post["status"],
        "last_read_id": last_read_id,
        "last_read_time": last_read_time
    })


# ==============================================================================
# SECURITY HELPERS (LOCKOUT, IP LIMITS, BANNED IDENTIFIERS, RECOVERY CODES)
# ==============================================================================
def _parse_utc_ts(ts_val):
    if not ts_val:
        return None
    if isinstance(ts_val, datetime):
        return ts_val.replace(tzinfo=timezone.utc) if ts_val.tzinfo is None else ts_val
    try:
        return datetime.strptime(str(ts_val)[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _client_ip():
    fwd = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return fwd or request.remote_addr or "unknown"


def _check_ip_rate_limit(action, max_attempts=15, window_minutes=15):
    ip = _client_ip()
    rows = db.execute("SELECT attempts, window_start FROM ip_rate_limits WHERE ip_address = ? AND action = ?", ip, action)
    if not rows:
        return False
    ws = _parse_utc_ts(rows[0]["window_start"])
    if not ws or datetime.now(timezone.utc) - ws > timedelta(minutes=window_minutes):
        return False
    return (rows[0]["attempts"] or 0) >= max_attempts


def _record_ip_failure(action, window_minutes=15):
    ip = _client_ip()
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    rows = db.execute("SELECT id, attempts, window_start FROM ip_rate_limits WHERE ip_address = ? AND action = ?", ip, action)
    if not rows:
        db.execute(
            "INSERT INTO ip_rate_limits (ip_address, action, attempts, window_start) VALUES (?, ?, 1, ?)",
            ip, action, now_str,
        )
        return
    ws = _parse_utc_ts(rows[0]["window_start"])
    if not ws or datetime.now(timezone.utc) - ws > timedelta(minutes=window_minutes):
        db.execute("UPDATE ip_rate_limits SET attempts = 1, window_start = ? WHERE id = ?", now_str, rows[0]["id"])
    else:
        db.execute("UPDATE ip_rate_limits SET attempts = attempts + 1 WHERE id = ?", rows[0]["id"])


def _reset_ip_limit(action):
    db.execute("DELETE FROM ip_rate_limits WHERE ip_address = ? AND action = ?", _client_ip(), action)


def _check_banned_or_duplicate_identifiers(email, phone, exclude_user_id=None):
    norm_email = normalize_email(email)
    norm_phone = normalize_phone(phone)
    email_hash = hmac_identifier(norm_email, app.secret_key) if norm_email else ""
    phone_hash = hmac_identifier(norm_phone, app.secret_key) if norm_phone else ""

    if email_hash:
        b = db.execute("SELECT id FROM banned_identifiers WHERE identifier_type = 'email' AND identifier_hash = ?", email_hash)
        if b:
            return "banned", "This account cannot be created. Contact support."
    if phone_hash:
        b = db.execute("SELECT id FROM banned_identifiers WHERE identifier_type = 'phone' AND identifier_hash = ?", phone_hash)
        if b:
            return "banned", "This account cannot be created. Contact support."

    users = db.execute("SELECT id, email, phone FROM users")
    for u in users:
        if exclude_user_id and u["id"] == exclude_user_id:
            continue
        if norm_email and normalize_email(u.get("email")) == norm_email:
            return "duplicate", "An account with this email or phone already exists."
        if norm_phone and len(norm_phone) >= 10 and normalize_phone(u.get("phone")) == norm_phone:
            return "duplicate", "An account with this email or phone already exists."
    return None, None


def _store_recovery_codes(user_id):
    db.execute("DELETE FROM recovery_codes WHERE user_id = ?", user_id)
    plain_codes = generate_recovery_codes(8)
    for code in plain_codes:
        db.execute(
            "INSERT INTO recovery_codes (user_id, code_hash) VALUES (?, ?)",
            user_id, generate_password_hash(code, method="pbkdf2:sha256:100000"),
        )
    return plain_codes


def _log_security_event(user_id, event, details=None):
    try:
        db.execute("INSERT INTO security_logs (user_id, event, details) VALUES (?, ?, ?)", user_id, event, details)
    except Exception as exc:
        app.logger.warning("Failed to write security log: %s", exc)


# ==============================================================================
# AUTHENTICATION
# ==============================================================================
@app.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def register():
    """Register user with validation, Davangere service-area check, and immediate login."""
    def _reg_error(msg, status=400):
        flash(msg, "danger")
        return render_template("register.html", form_data=request.form), status

    if request.method == "POST":
        if not verify_csrf():
            return _reg_error("Your form session expired. Please submit again.", 400)
        if _check_ip_rate_limit("register", max_attempts=10, window_minutes=60):
            return render_template("429.html"), 429

        username = request.form.get("username", "").strip()
        email_raw = request.form.get("email", "").strip().lower()
        email = email_raw if email_raw else None
        neighborhood = request.form.get("neighborhood", "").strip()
        pincode = request.form.get("pincode", "").strip()
        phone = request.form.get("phone", "").strip()
        bio = request.form.get("bio", "").strip()
        lat_raw = request.form.get("latitude", "").strip()
        lng_raw = request.form.get("longitude", "").strip()
        password = request.form.get("password")
        confirmation = request.form.get("confirmation")

        if not username or not email or not neighborhood or not password:
            return _reg_error("Must provide username, email, neighborhood, and password.", 400)

        if not USERNAME_REGEX.match(username):
            return _reg_error("Username must be 3-20 characters and contain only letters, numbers, or underscores.", 400)

        if email is not None and (not EMAIL_REGEX.match(email) or len(email) > 80):
            return _reg_error("Please provide a valid email address.", 400)

        if pincode and not re.match(r"^\d{6}$", pincode):
            return _reg_error("PIN code must be 6 digits (e.g. 577005).", 400)

        ok_pw, pw_err = validate_password_strength(password)
        if not ok_pw:
            return _reg_error(pw_err, 400)

        if password != confirmation:
            return _reg_error("Passwords do not match.", 400)

        existing = db.execute("SELECT id FROM users WHERE LOWER(username) = LOWER(?)", username)
        if existing:
            return _reg_error("That username is already registered. Please choose another username or log in.", 400)

        err_kind, err_msg = _check_banned_or_duplicate_identifiers(email, phone)
        if err_kind:
            _record_ip_failure("register", window_minutes=60)
            return _reg_error(err_msg, 403 if err_kind == "banned" else 400)

        latitude = None
        longitude = None
        try:
            if lat_raw and lng_raw:
                latitude = float(lat_raw)
                longitude = float(lng_raw)
                if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
                    return _reg_error("Invalid coordinates.", 400)
                if not is_within_service_area(latitude, longitude):
                    return _reg_error("NeighborGrid currently serves Davangere, Karnataka only. Please select a location within Davangere.", 400)
        except ValueError:
            pass

        pw_hash = generate_password_hash(password)
        insert_sql = """INSERT INTO users (username, email, hash, neighborhood, pincode, phone, bio, latitude, longitude, session_version)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)"""
        try:
            user_id = db.execute(
                insert_sql,
                username, email, pw_hash, neighborhood, pincode, phone, bio, latitude, longitude
            )
        except Exception as exc:
            err_str = str(exc).lower()
            if "pkey" in err_str and db.backend == "postgres":
                # Auto-heal stale Postgres SERIAL sequence and retry once
                db.execute("SELECT setval(pg_get_serial_sequence('users', 'id'), COALESCE((SELECT MAX(id) FROM users), 1), true)")
                user_id = db.execute(
                    insert_sql,
                    username, email, pw_hash, neighborhood, pincode, phone, bio, latitude, longitude
                )
            elif "unique" in err_str or "duplicate" in err_str:
                return _reg_error("That username or email is already registered. Please try logging in.", 400)
            else:
                app.logger.exception("Unexpected error during /register INSERT: %s", exc)
                return _reg_error("We could not create your account due to a server error. Please try again in a moment.", 500)

        plain_codes = _store_recovery_codes(user_id)
        _log_security_event(user_id, "account_registered")

        session.clear()
        session.permanent = True
        session["user_id"] = user_id
        session["username"] = username
        session["neighborhood"] = neighborhood
        session["user_loc_name"] = neighborhood
        session["user_lat"] = latitude
        session["user_lng"] = longitude
        session["has_location"] = bool(latitude and longitude)
        session["is_admin"] = 0
        session["session_version"] = 1
        session["pending_recovery_codes"] = plain_codes
        session["csrf_token"] = secrets.token_hex(16)

        flash(f"Swagat hai! Welcome to NeighborGrid, {username}! Save your recovery codes below.", "success")
        return redirect("/recovery-codes")

    return render_template("register.html", form_data={})


@app.route("/recovery-codes", methods=["GET", "POST"])
@login_required
def recovery_codes_view():
    """Display one-time recovery codes after signup or regeneration."""
    if request.method == "POST":
        if not verify_csrf():
            return apology("Invalid security token", 400)
        if request.form.get("saved_confirmed") != "on":
            flash("Please confirm you have saved your recovery codes before continuing.", "warning")
            return redirect("/recovery-codes")
        session.pop("pending_recovery_codes", None)
        flash("Recovery codes saved! Keep them in a safe place.", "success")
        return redirect("/")

    codes = session.get("pending_recovery_codes")
    if not codes:
        return redirect("/")
    return render_template("recovery_codes.html", codes=codes)


@app.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per hour")
def forgot_password():
    """Reset password using a single-use recovery code (no email required)."""
    if request.method == "POST":
        if not verify_csrf():
            return apology("Invalid security token", 400)
        if _check_ip_rate_limit("forgot_password", max_attempts=5, window_minutes=60):
            return render_template("429.html"), 429

        username = request.form.get("username", "").strip()
        code_input = request.form.get("recovery_code", "").strip().upper()
        password = request.form.get("password")
        confirmation = request.form.get("confirmation")

        if not username or not code_input or not password:
            return apology("Please provide username, recovery code, and new password.", 400)
        ok_pw, pw_err = validate_password_strength(password)
        if not ok_pw:
            return apology(pw_err, 400)
        if password != confirmation:
            return apology("Passwords do not match.", 400)

        rows = db.execute("SELECT * FROM users WHERE LOWER(username) = LOWER(?)", username)
        now_utc = datetime.now(timezone.utc)
        if rows:
            locked_until = _parse_utc_ts(rows[0].get("locked_until"))
            if locked_until and locked_until > now_utc:
                _record_ip_failure("forgot_password", window_minutes=60)
                return apology("Invalid username or recovery code, or account temporarily locked.", 403)

        matched_code = None
        if rows and not rows[0].get("is_banned"):
            unused = db.execute(
                "SELECT id, code_hash FROM recovery_codes WHERE user_id = ? AND used_at IS NULL",
                rows[0]["id"],
            )
            for rc in unused:
                if check_password_hash(rc["code_hash"], code_input):
                    matched_code = rc
                    break

        if not rows or not matched_code:
            _record_ip_failure("forgot_password", window_minutes=60)
            if rows:
                new_fails = (rows[0].get("failed_login_count") or 0) + 1
                if new_fails >= 5:
                    lock_str = (now_utc + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
                    db.execute("UPDATE users SET failed_login_count = ?, locked_until = ? WHERE id = ?", new_fails, lock_str, rows[0]["id"])
                else:
                    db.execute("UPDATE users SET failed_login_count = ? WHERE id = ?", new_fails, rows[0]["id"])
            return apology("Invalid username or recovery code.", 403)

        uid = rows[0]["id"]
        db.execute("UPDATE recovery_codes SET used_at = CURRENT_TIMESTAMP WHERE id = ?", matched_code["id"])
        db.execute(
            """UPDATE users
               SET hash = ?, failed_login_count = 0, locked_until = NULL, must_change_password = 0,
                   session_version = COALESCE(session_version, 1) + 1
               WHERE id = ?""",
            generate_password_hash(password), uid,
        )
        _reset_ip_limit("forgot_password")
        _log_security_event(uid, "password_reset_recovery_code")
        rem = db.execute("SELECT COUNT(id) AS cnt FROM recovery_codes WHERE user_id = ? AND used_at IS NULL", uid)
        rem_cnt = rem[0]["cnt"] if rem else 0
        flash(f"Password reset successfully! You have {rem_cnt} unused recovery code(s) remaining.", "success")
        return redirect("/login")

    return render_template("forgot_password.html")


@app.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def login():
    """Log user in with lockout protection and safe redirect."""
    next_url = request.args.get("next") or request.form.get("next")
    if not is_safe_url(next_url):
        next_url = "/"

    if request.method == "POST":
        if not verify_csrf():
            return apology("Invalid security token", 400)
        if _check_ip_rate_limit("login", max_attempts=15, window_minutes=15):
            return render_template("429.html"), 429

        username = request.form.get("username", "").strip()
        password = request.form.get("password")

        if not username or not password:
            return apology("Must provide username and password", 400)

        rows = db.execute("SELECT * FROM users WHERE LOWER(username) = LOWER(?)", username)
        now_utc = datetime.now(timezone.utc)
        if rows:
            locked_until = _parse_utc_ts(rows[0].get("locked_until"))
            if locked_until and locked_until > now_utc:
                _record_ip_failure("login", window_minutes=15)
                return apology("Invalid username and/or password, or account temporarily locked. Please try again later.", 403)

        if len(rows) != 1 or not check_password_hash(rows[0]["hash"], password):
            _record_ip_failure("login", window_minutes=15)
            if rows:
                new_fails = (rows[0].get("failed_login_count") or 0) + 1
                if new_fails >= 5:
                    lock_str = (now_utc + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
                    db.execute("UPDATE users SET failed_login_count = ?, locked_until = ? WHERE id = ?", new_fails, lock_str, rows[0]["id"])
                else:
                    db.execute("UPDATE users SET failed_login_count = ? WHERE id = ?", new_fails, rows[0]["id"])
            return apology("Invalid username and/or password", 403)

        user = rows[0]
        if user.get("is_banned"):
            return apology("Your account has been suspended for community guidelines violations.", 403)

        db.execute("UPDATE users SET failed_login_count = 0, locked_until = NULL WHERE id = ?", user["id"])
        _reset_ip_limit("login")

        # Regenerate session on login
        session.clear()
        session.permanent = True
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["neighborhood"] = user["neighborhood"]
        session["user_loc_name"] = user["neighborhood"]
        session["is_admin"] = user["is_admin"]
        session["session_version"] = user.get("session_version") or 1
        session["csrf_token"] = secrets.token_hex(16)

        if user.get("latitude") and user.get("longitude"):
            session["user_lat"] = user["latitude"]
            session["user_lng"] = user["longitude"]
            session["has_location"] = True
        else:
            session["has_location"] = False

        flash(f"Welcome back, {user['username']}! Namaste.", "success")
        return redirect(next_url)

    return render_template("login.html", next=next_url)


@app.route("/logout", methods=["POST"])
def logout():
    """Log user out via CSRF-protected POST"""
    if not verify_csrf():
        return apology("Invalid security token", 400)
    session.clear()
    flash("You have been logged out.", "info")
    return redirect("/")


@app.route("/guidelines")
def guidelines():
    """Community Guidelines and safety principles"""
    return render_template("guidelines.html")


# ==============================================================================
# POSTS & MUTUAL-AID LIFECYCLE
# ==============================================================================
@app.route("/post/new", methods=["GET", "POST"])
@login_required
@limiter.limit("20 per minute")
def new_post():
    """Create a new mutual-aid request or offer with inline commercial/privacy validation."""
    categories = db.execute("SELECT * FROM categories ORDER BY id ASC")

    def _post_error(msg, status=400):
        flash(msg, "danger")
        return render_template("new_post.html", categories=categories, form_data=request.form), status

    if request.method == "POST":
        if not verify_csrf():
            return _post_error("Your form session expired. Please submit again.", 400)

        post_type = request.form.get("post_type")
        category_id = request.form.get("category_id")
        urgency = request.form.get("urgency", "standard")
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        location_details = request.form.get("location_details", "").strip()
        lat_raw = request.form.get("latitude", "").strip()
        lng_raw = request.form.get("longitude", "").strip()
        expires_at = request.form.get("expires_at") or None

        if post_type not in ["request", "offer"]:
            return _post_error("Invalid post type.", 400)

        if not title or len(title) > 120:
            return _post_error("Title is required and must be under 120 characters.", 400)

        if not description or len(description) > 2000:
            return _post_error("Description is required and must be under 2000 characters.", 400)

        # Enforce non-commercial mutual aid
        is_comm, match_term = check_commercial_content(title, description, location_details)
        if is_comm:
            return _post_error(
                f"NeighborGrid is strictly non-commercial. Buying, selling, pricing, or payment language ('{match_term}') is not permitted. Please remove any prices or commercial terms.",
                400,
            )

        # Enforce public meeting point (prevent accidental private home addresses)
        has_priv_addr, addr_term = check_private_address(location_details)
        if has_priv_addr and not request.form.get("confirm_landmark"):
            return _post_error(
                f"Privacy Notice: Your location details ('{addr_term}') appear to contain a private home or flat address. For neighbor safety, please use a public meeting point (such as Bapuji College Gate, Jayadeva Circle, a park entrance, or a corner shop).",
                400,
            )

        cat_rows = db.execute("SELECT id FROM categories WHERE id = ?", category_id)
        if not cat_rows:
            return _post_error("Invalid category selected.", 400)

        latitude = None
        longitude = None
        try:
            if lat_raw and lng_raw:
                latitude = float(lat_raw)
                longitude = float(lng_raw)
                if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
                    return _post_error("Invalid coordinates.", 400)
                if not is_within_service_area(latitude, longitude):
                    return _post_error("NeighborGrid currently serves Davangere, Karnataka only. Please choose a location within Davangere.", 400)
        except ValueError:
            pass

        chosen_locality = request.form.get("neighborhood", "").strip()
        user_neighborhood = chosen_locality or session.get("neighborhood") or "Vidyanagar, Davangere"
        if "Current" in user_neighborhood or "Location" in user_neighborhood or "Bengaluru" in user_neighborhood:
            user_neighborhood = "Vidyanagar, Davangere"

        if latitude is None:
            for loc in DAVANGERE_LOCALITIES:
                if loc["name"].lower() == user_neighborhood.lower():
                    latitude = loc["lat"]
                    longitude = loc["lng"]
                    break
        if latitude is None and session.get("user_lat"):
            latitude = session.get("user_lat")
            longitude = session.get("user_lng")

        post_id = db.execute(
            """INSERT INTO posts (user_id, post_type, category_id, title, description, urgency, neighborhood, location_details, latitude, longitude, expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            session["user_id"], post_type, category_id, title, description, urgency, user_neighborhood, location_details, latitude, longitude, expires_at
        )

        flash("Your post is now live on the mohalla map!", "success")
        return redirect(f"/post/{post_id}")

    return render_template("new_post.html", categories=categories, form_data={})


@app.route("/post/<int:post_id>")
def post_detail(post_id):
    """
    View post details, small embedded map, poster's reputation badge,
    direct messages thread, ratings, and contextual CTA.
    """
    posts = db.execute(
        """SELECT p.*, c.name AS category, c.icon AS category_icon, u.username, u.created_at AS user_joined
           FROM posts p
           JOIN users u ON u.id = p.user_id
           JOIN categories c ON c.id = p.category_id
           WHERE p.id = ?""",
        post_id
    )
    if not posts:
        return render_template("404.html"), 404

    post = posts[0]
    user_id = session.get("user_id")
    is_owner = (user_id == post["user_id"])

    # If hidden or flagged, only admin or author can view
    if (post["is_hidden"] or post.get("is_flagged")) and not is_owner and not session.get("is_admin"):
        return apology("This post has been removed or flagged for review by community moderators", 404)

    # Calculate distance from viewer
    distance_km = None
    if session.get("user_lat") and session.get("user_lng") and post.get("latitude") and post.get("longitude"):
        distance_km = haversine_km(session["user_lat"], session["user_lng"], post["latitude"], post["longitude"])

    # Jitter coordinates for public display
    post_display_lat = jitter_coordinate(post.get("latitude"))
    post_display_lng = jitter_coordinate(post.get("longitude"))

    # Fetch poster's reputation stats (completed acts + average rating)
    poster_stats = db.execute(
        """SELECT 
               (SELECT COUNT(DISTINCT p2.id) FROM posts p2 
                LEFT JOIN matches m2 ON m2.post_id = p2.id AND m2.status = 'accepted'
                WHERE p2.status = 'completed' AND (p2.user_id = ? OR m2.responder_id = ?)) AS completed_count,
               (SELECT AVG(r.score) FROM ratings r WHERE r.recipient_id = ?) AS avg_rating,
               (SELECT COUNT(r.id) FROM ratings r WHERE r.recipient_id = ?) AS rating_count
        """,
        post["user_id"], post["user_id"], post["user_id"], post["user_id"]
    )
    poster_completed_count = poster_stats[0]["completed_count"] if poster_stats else 0
    poster_avg_rating = round(poster_stats[0]["avg_rating"], 1) if (poster_stats and poster_stats[0]["avg_rating"]) else None
    poster_rating_count = poster_stats[0]["rating_count"] if poster_stats else 0

    # Owner view of responses (username only; never expose email/phone)
    responses = []
    if is_owner:
        responses = db.execute(
            """SELECT m.*, u.username
               FROM matches m
               JOIN users u ON u.id = m.responder_id
               WHERE m.post_id = ?
               ORDER BY m.created_at DESC""",
            post_id
        )

    # Check if current visitor has responded
    user_match = None
    if user_id and not is_owner:
        match_rows = db.execute(
            "SELECT * FROM matches WHERE post_id = ? AND responder_id = ?",
            post_id, user_id
        )
        if match_rows:
            user_match = match_rows[0]

    # Check for accepted match to unlock in-app chat (username only; never expose email/phone)
    accepted_match = None
    acc_rows = db.execute(
        """SELECT m.*, u.username AS responder_username
           FROM matches m
           JOIN users u ON u.id = m.responder_id
           WHERE m.post_id = ? AND m.status = 'accepted'""",
        post_id
    )
    if acc_rows:
        accepted_match = acc_rows[0]

    is_accepted_responder = bool(accepted_match and user_id == accepted_match["responder_id"])
    can_chat = bool(is_owner or is_accepted_responder) and bool(accepted_match)

    # Fetch in-app messages if accepted match exists
    messages = []
    if can_chat:
        messages = db.execute(
            """SELECT msg.*, u.username AS sender_username
               FROM messages msg
               JOIN users u ON u.id = msg.sender_id
               WHERE msg.post_id = ?
               ORDER BY msg.created_at ASC""",
            post_id
        )
        # Mark messages to current user as read
        if user_id:
            db.execute("UPDATE messages SET is_read = 1 WHERE post_id = ? AND receiver_id = ?", post_id, user_id)

    # Fetch ratings / reviews if completed
    ratings = []
    user_has_rated = False
    if post["status"] == "completed":
        ratings = db.execute(
            """SELECT r.*, u_rater.username AS rater_username, u_rec.username AS recipient_username
               FROM ratings r
               JOIN users u_rater ON u_rater.id = r.rater_id
               JOIN users u_rec ON u_rec.id = r.recipient_id
               WHERE r.post_id = ?
               ORDER BY r.created_at DESC""",
            post_id
        )
        if user_id:
            rated_rows = db.execute("SELECT id FROM ratings WHERE post_id = ? AND rater_id = ?", post_id, user_id)
            user_has_rated = bool(rated_rows)

    repost_available = False
    repost_reason = ""
    repost_count = post.get("repost_count") or 0
    if is_owner and post["status"] == "open" and not post.get("is_hidden"):
        if repost_count >= 3:
            repost_reason = "Maximum of 3 reposts reached."
        else:
            last_rep = _parse_utc_ts(post.get("last_reposted_at"))
            if last_rep and datetime.now(timezone.utc) < last_rep + timedelta(hours=24):
                rem_secs = int((last_rep + timedelta(hours=24) - datetime.now(timezone.utc)).total_seconds())
                hrs, rem = divmod(rem_secs, 3600)
                mins = max(1, rem // 60)
                repost_reason = f"Available in {hrs}h {mins}m"
            else:
                repost_available = True

    return render_template(
        "post_detail.html",
        post=post,
        is_owner=is_owner,
        distance_km=distance_km,
        post_display_lat=post_display_lat,
        post_display_lng=post_display_lng,
        poster_completed_count=poster_completed_count,
        poster_avg_rating=poster_avg_rating,
        poster_rating_count=poster_rating_count,
        responses=responses,
        user_match=user_match,
        accepted_match=accepted_match,
        is_accepted_responder=is_accepted_responder,
        can_chat=can_chat,
        messages=messages,
        ratings=ratings,
        user_has_rated=user_has_rated,
        repost_available=repost_available,
        repost_reason=repost_reason,
        repost_count=repost_count,
    )


@app.route("/post/<int:post_id>/messages", methods=["POST"])
@login_required
@limiter.limit("30 per minute")
def send_message(post_id):
    """Send in-app direct message between post owner and accepted helper"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    post_rows = db.execute("SELECT * FROM posts WHERE id = ?", post_id)
    if not post_rows:
        return apology("Post not found", 404)
    post = post_rows[0]

    acc_rows = db.execute(
        "SELECT * FROM matches WHERE post_id = ? AND status = 'accepted'",
        post_id
    )
    if not acc_rows:
        return apology("Chat is only enabled once a match is accepted", 403)

    accepted_match = acc_rows[0]
    user_id = session["user_id"]

    if user_id == post["user_id"]:
        receiver_id = accepted_match["responder_id"]
    elif user_id == accepted_match["responder_id"]:
        receiver_id = post["user_id"]
    else:
        return apology("You are not part of this accepted mutual-aid match", 403)

    content = request.form.get("content", "").strip() if request.form else ""
    if not content and request.is_json:
        content = (request.get_json(silent=True) or {}).get("content", "").strip()

    idempotency_key = request.form.get("idempotency_key") if request.form else None
    if not idempotency_key and request.is_json:
        idempotency_key = (request.get_json(silent=True) or {}).get("idempotency_key")

    if not content or len(content) > 1000:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
            return jsonify({"error": "Message must be between 1 and 1000 characters"}), 400
        return apology("Message must be between 1 and 1000 characters", 400)

    # Prevent duplicate messages if double-clicked / retried with the same idempotency_key
    if idempotency_key:
        existing = db.execute(
            "SELECT id, post_id, sender_id, content, created_at FROM messages WHERE post_id = ? AND sender_id = ? AND idempotency_key = ?",
            post_id, user_id, idempotency_key
        )
        if existing:
            msg = existing[0]
            if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
                return jsonify({
                    "status": "ok",
                    "id": msg["id"],
                    "sender": session["username"],
                    "content": msg["content"],
                    "created_at": msg["created_at"],
                    "is_duplicate": True
                })
            return redirect(f"/post/{post_id}#chatSection")

    msg_id = db.execute(
        """INSERT INTO messages (post_id, sender_id, receiver_id, content, idempotency_key)
           VALUES (?, ?, ?, ?, ?)""",
        post_id, user_id, receiver_id, content, idempotency_key
    )

    # Fetch created timestamp
    saved_msg = db.execute("SELECT id, created_at FROM messages WHERE id = ?", msg_id)
    created_at = saved_msg[0]["created_at"] if saved_msg else ""

    if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
        return jsonify({
            "status": "ok",
            "id": msg_id,
            "sender": session["username"],
            "content": content,
            "created_at": created_at
        })

    flash("Message sent to your neighbor!", "success")
    return redirect(f"/post/{post_id}#chatSection")


@app.route("/post/<int:post_id>/rate", methods=["POST"])
@login_required
def rate_match(post_id):
    """Leave a star rating and review after post completion"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    post_rows = db.execute("SELECT * FROM posts WHERE id = ?", post_id)
    if not post_rows or post_rows[0]["status"] != "completed":
        return apology("You can only rate completed collaborations", 400)
    post = post_rows[0]

    acc_rows = db.execute("SELECT * FROM matches WHERE post_id = ? AND status = 'accepted'", post_id)
    if not acc_rows:
        return apology("No accepted match found to review", 400)

    accepted_match = acc_rows[0]
    user_id = session["user_id"]

    if user_id == post["user_id"]:
        recipient_id = accepted_match["responder_id"]
    elif user_id == accepted_match["responder_id"]:
        recipient_id = post["user_id"]
    else:
        return apology("Only participants in this match can submit a review", 403)

    try:
        score = int(request.form.get("score", 5))
        if score < 1 or score > 5:
            return apology("Score must be between 1 and 5", 400)
    except ValueError:
        return apology("Invalid rating score", 400)

    feedback = request.form.get("feedback", "").strip()

    try:
        db.execute(
            """INSERT INTO ratings (post_id, rater_id, recipient_id, score, feedback)
               VALUES (?, ?, ?, ?, ?)""",
            post_id, user_id, recipient_id, score, feedback
        )
        flash("Dhanyavaad! Your review and star rating has been published.", "success")
    except Exception:
        flash("You have already submitted a rating for this collaboration.", "info")

    return redirect(f"/post/{post_id}")


@app.route("/post/<int:post_id>/respond", methods=["POST"])
@login_required
@limiter.limit("15 per minute")
def respond_post(post_id):
    """Respond to a neighbor's post"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    post_rows = db.execute("SELECT user_id, status FROM posts WHERE id = ?", post_id)
    if not post_rows:
        return apology("Post not found", 404)

    post = post_rows[0]
    if post["status"] != "open":
        return apology("This post is no longer accepting responses", 400)

    if post["user_id"] == session["user_id"]:
        return apology("You cannot respond to your own post", 400)

    message = request.form.get("message", "").strip()
    if len(message) > 500:
        return apology("Message exceeds 500 characters limit", 400)

    try:
        db.execute(
            """INSERT INTO matches (post_id, responder_id, message)
               VALUES (?, ?, ?)""",
            post_id, session["user_id"], message
        )
    except Exception:
        flash("You have already submitted an offer on this post.", "info")
        return redirect(f"/post/{post_id}")

    flash("Your offer has been sent to the neighbor!", "success")
    return redirect(f"/post/{post_id}")


@app.route("/match/<int:match_id>/accept", methods=["POST"])
@login_required
def accept_match(match_id):
    """Accept a response and unlock direct messaging and contact info (Owner only)"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    rows = db.execute(
        """SELECT m.id, m.post_id, p.user_id AS owner, p.status
           FROM matches m JOIN posts p ON p.id = m.post_id
           WHERE m.id = ?""",
        match_id
    )
    if not rows or rows[0]["owner"] != session["user_id"] or rows[0]["status"] != "open":
        return apology("Unauthorized action on this post", 403)

    post_id = rows[0]["post_id"]
    db.execute("UPDATE matches SET status = 'accepted' WHERE id = ?", match_id)
    db.execute("UPDATE matches SET status = 'declined' WHERE post_id = ? AND id != ?", post_id, match_id)
    db.execute("UPDATE posts SET status = 'in_progress', updated_at = CURRENT_TIMESTAMP WHERE id = ?", post_id)

    flash("Neighbor response accepted! Contact details and direct chat are now unlocked below.", "success")
    return redirect(f"/post/{post_id}")


@app.route("/match/<int:match_id>/decline", methods=["POST"])
@login_required
def decline_match(match_id):
    """Decline a response (Owner only)"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    rows = db.execute(
        """SELECT m.id, m.post_id, p.user_id AS owner
           FROM matches m JOIN posts p ON p.id = m.post_id
           WHERE m.id = ?""", match_id
    )
    if not rows or rows[0]["owner"] != session["user_id"]:
        return apology("Unauthorized action", 403)

    post_id = rows[0]["post_id"]
    db.execute("UPDATE matches SET status = 'declined' WHERE id = ?", match_id)
    flash("Response declined.", "info")
    return redirect(f"/post/{post_id}")


@app.route("/post/<int:post_id>/complete", methods=["POST"])
@login_required
def complete_post(post_id):
    """Mark an in_progress post as completed (Owner only)"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    rows = db.execute("SELECT user_id, status FROM posts WHERE id = ?", post_id)
    if not rows or rows[0]["user_id"] != session["user_id"]:
        return apology("Unauthorized action: only post creator can mark as completed", 403)

    if rows[0]["status"] != "in_progress":
        return apology("Only in-progress posts can be marked as completed", 400)

    db.execute(
        "UPDATE posts SET status = 'completed', completed_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        post_id
    )
    flash("Bahut badhiya! Mutual aid completed. Please leave a rating and review below.", "success")
    return redirect(f"/post/{post_id}")


@app.route("/post/<int:post_id>/cancel", methods=["POST"])
@login_required
def cancel_post(post_id):
    """Cancel an open or in_progress post (Owner only)"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    rows = db.execute("SELECT user_id, status FROM posts WHERE id = ?", post_id)
    if not rows or rows[0]["user_id"] != session["user_id"]:
        return apology("Unauthorized action: only post creator can cancel", 403)

    if rows[0]["status"] not in ["open", "in_progress"]:
        return apology("Cannot cancel a completed or already cancelled post", 400)

    db.execute("UPDATE posts SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP WHERE id = ?", post_id)
    flash("Post has been cancelled.", "info")
    return redirect(f"/post/{post_id}")


@app.route("/post/<int:post_id>/delete", methods=["POST"])
@login_required
def delete_post(post_id):
    """Delete a post permanently (Owner or Admin only)"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    rows = db.execute("SELECT user_id FROM posts WHERE id = ?", post_id)
    if not rows:
        return apology("Post not found", 404)

    if rows[0]["user_id"] != session["user_id"] and not session.get("is_admin"):
        return apology("Unauthorized action", 403)

    db.execute("DELETE FROM posts WHERE id = ?", post_id)
    flash("Post has been permanently removed.", "info")
    return redirect("/dashboard")


@app.route("/post/<int:post_id>/repost", methods=["POST"])
@login_required
@limiter.limit("5 per hour", key_func=lambda: f"user:{session.get('user_id') or request.remote_addr}")
def repost_post(post_id):
    """Renew/repost an open, visible post (Owner only, 24h cooldown, max 3 reposts)."""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    user_rows = db.execute("SELECT is_banned FROM users WHERE id = ?", session["user_id"])
    if not user_rows or user_rows[0].get("is_banned"):
        return apology("Unauthorized action", 403)

    rows = db.execute("SELECT * FROM posts WHERE id = ?", post_id)
    if not rows:
        return apology("Post not found", 404)
    post = rows[0]
    if post["user_id"] != session["user_id"]:
        return apology("Unauthorized action", 403)

    if post["status"] != "open" or post.get("is_hidden"):
        flash("Only open, visible posts can be reposted.", "warning")
        return apology("Only open, visible posts can be reposted.", 409)

    repost_count = post.get("repost_count") or 0
    if repost_count >= 3:
        flash("This post has reached the maximum of 3 reposts.", "warning")
        return apology("This post has reached the maximum of 3 reposts.", 409)

    last_rep = _parse_utc_ts(post.get("last_reposted_at"))
    if last_rep:
        next_allowed = last_rep + timedelta(hours=24)
        now_utc = datetime.now(timezone.utc)
        if now_utc < next_allowed:
            rem_secs = int((next_allowed - now_utc).total_seconds())
            hrs, rem = divmod(rem_secs, 3600)
            mins = max(1, rem // 60)
            msg = f"Repost cooldown active. You can repost again in {hrs}h {mins}m."
            flash(msg, "warning")
            return apology(msg, 409)

    db.execute(
        """UPDATE posts
           SET created_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP,
               last_reposted_at = CURRENT_TIMESTAMP, repost_count = COALESCE(repost_count, 0) + 1
           WHERE id = ?""",
        post_id,
    )
    flash("Post has been renewed and brought back to the top of the mohalla feed!", "success")
    return redirect(f"/post/{post_id}")


@app.route("/post/<int:post_id>/edit", methods=["GET", "POST"])
@login_required
def edit_post(post_id):
    """Edit title, description, category, and location while post is still open (Owner only)"""
    rows = db.execute("SELECT * FROM posts WHERE id = ?", post_id)
    if not rows or rows[0]["user_id"] != session["user_id"]:
        return apology("Unauthorized action: you can only edit your own posts", 403)

    post = rows[0]
    if post["status"] != "open":
        return apology("Only open posts can be edited", 400)

    if request.method == "POST":
        if not verify_csrf():
            return apology("Invalid security token", 400)

        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        location_details = request.form.get("location_details", "").strip()
        lat_raw = request.form.get("latitude", "").strip()
        lng_raw = request.form.get("longitude", "").strip()
        category_id = request.form.get("category_id")
        urgency = request.form.get("urgency", "standard")

        if not title or len(title) > 120:
            return apology("Title is required and must be under 120 characters", 400)
        if not description or len(description) > 2000:
            return apology("Description is required and must be under 2000 characters", 400)

        # ----------------------------------------------------------------------
        # ENFORCE NO BUYING / SELLING (COMMERCIAL CONTENT FILTER ON EDIT)
        # ----------------------------------------------------------------------
        is_comm, match_term = check_commercial_content(title, description, location_details)
        if is_comm:
            return apology(
                f"NeighborGrid is strictly non-commercial. Buying, selling, pricing, or payment language ('{match_term}') is not permitted. Please remove any prices or commercial terms.",
                400
            )

        # ----------------------------------------------------------------------
        # ENFORCE PUBLIC MEETING POINT (RESIDENTIAL ADDRESS WARNING - B2)
        # ----------------------------------------------------------------------
        has_priv_addr, addr_term = check_private_address(location_details)
        if has_priv_addr and not request.form.get("confirm_landmark"):
            return apology(
                f"Privacy Notice: Your location details ('{addr_term}') appear to contain a private home or flat address. For neighbor safety, please use a public meeting point (such as a metro gate, park entrance, temple, or shop).",
                400
            )

        latitude = None
        longitude = None
        try:
            if lat_raw and lng_raw:
                latitude = float(lat_raw)
                longitude = float(lng_raw)
                if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
                    latitude, longitude = None, None
        except ValueError:
            pass

        db.execute(
            """UPDATE posts 
               SET title = ?, description = ?, category_id = ?, urgency = ?, location_details = ?, latitude = ?, longitude = ?, updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            title, description, category_id, urgency, location_details, latitude, longitude, post_id
        )
        flash("Post updated successfully.", "success")
        return redirect(f"/post/{post_id}")

    categories = db.execute("SELECT * FROM categories ORDER BY id ASC")
    return render_template("edit_post.html", post=post, categories=categories)


@app.route("/dashboard")
@login_required
def dashboard():
    """User dashboard: My Posts, Offers I Made, Responses to My Posts, Completed, Repost options"""
    user_id = session["user_id"]

    my_posts = db.execute(
        """SELECT p.*, c.name AS category,
                  CASE WHEN p.status = 'open' AND (p.created_at < datetime('now', '-14 days')) THEN 1 ELSE 0 END AS is_expired
           FROM posts p
           JOIN categories c ON c.id = p.category_id
           WHERE p.user_id = ? 
           ORDER BY p.created_at DESC""",
        user_id
    )

    incoming_responses = db.execute(
        """SELECT m.id, m.post_id, m.message, m.status, m.created_at,
                  p.title AS post_title, p.status AS post_status, p.post_type,
                  u.username AS responder_username
           FROM matches m
           JOIN posts p ON p.id = m.post_id
           JOIN users u ON u.id = m.responder_id
           WHERE p.user_id = ?
           ORDER BY m.created_at DESC""",
        user_id
    )

    sent_responses = db.execute(
        """SELECT m.id, m.post_id, m.status, m.created_at,
                  p.title AS post_title, u.username AS owner_username
           FROM matches m
           JOIN posts p ON p.id = m.post_id
           JOIN users u ON u.id = p.user_id
           WHERE m.responder_id = ?
           ORDER BY m.created_at DESC""",
        user_id
    )

    received_ratings = db.execute(
        """SELECT r.*, u.username AS rater_username, p.title AS post_title
           FROM ratings r
           JOIN users u ON u.id = r.rater_id
           JOIN posts p ON p.id = r.post_id
           WHERE r.recipient_id = ?
           ORDER BY r.created_at DESC""",
        user_id
    )

    return render_template(
        "dashboard.html",
        my_posts=my_posts,
        incoming_responses=incoming_responses,
        sent_responses=sent_responses,
        received_ratings=received_ratings
    )


@app.route("/profile")
@login_required
def profile_self_redirect():
    """Redirect /profile to the user's profile settings page."""
    return redirect("/profile/edit")


@app.route("/profile/edit", methods=["GET", "POST"])
@login_required
@limiter.limit("20 per hour", key_func=lambda: f"user:{session.get('user_id') or request.remote_addr}")
def profile_edit():
    """User profile & security settings page (owner only)."""
    uid = session["user_id"]
    rows = db.execute("SELECT * FROM users WHERE id = ?", uid)
    if not rows:
        session.clear()
        return redirect("/login")
    user = rows[0]

    can_change_username = True
    username_wait_days = 0
    last_uname_change = _parse_utc_ts(user.get("username_changed_at"))
    if last_uname_change:
        next_uname_at = last_uname_change + timedelta(days=30)
        now_utc = datetime.now(timezone.utc)
        if now_utc < next_uname_at:
            can_change_username = False
            username_wait_days = max(1, (next_uname_at - now_utc).days + 1)

    if request.method == "POST":
        if not verify_csrf():
            return apology("Invalid security token", 400)

        new_username = request.form.get("username", "").strip()
        new_email_raw = request.form.get("email", "").strip().lower()
        new_email = new_email_raw if new_email_raw else None
        new_phone = request.form.get("phone", "").strip()
        new_neighborhood = request.form.get("neighborhood", "").strip()
        current_password = request.form.get("current_password", "")

        if not new_username or not new_neighborhood:
            flash("Username and area/locality are required.", "danger")
            return redirect("/profile/edit")
        if not USERNAME_REGEX.match(new_username):
            flash("Username must be 3-20 characters (letters, numbers, underscores only).", "danger")
            return redirect("/profile/edit")
        if new_email and (not EMAIL_REGEX.match(new_email) or len(new_email) > 80):
            flash("Please provide a valid email address.", "danger")
            return redirect("/profile/edit")

        has_priv_addr, addr_term = check_private_address(new_neighborhood)
        if has_priv_addr:
            flash(f"Please enter a general neighbourhood or landmark, not a full home address ('{addr_term}').", "danger")
            return redirect("/profile/edit")

        username_changed = (new_username.lower() != (user["username"] or "").lower())
        if username_changed:
            if not can_change_username:
                flash(f"Username can only be changed once every 30 days (available in {username_wait_days} day(s)).", "warning")
                return redirect("/profile/edit")
            dup_u = db.execute("SELECT id FROM users WHERE LOWER(username) = LOWER(?) AND id != ?", new_username, uid)
            if dup_u:
                flash("That username is already taken.", "danger")
                return redirect("/profile/edit")

        email_changed = (normalize_email(new_email) != normalize_email(user.get("email")))
        phone_changed = (normalize_phone(new_phone) != normalize_phone(user.get("phone")))
        if email_changed or phone_changed:
            if not current_password or not check_password_hash(user["hash"], current_password):
                flash("Current password is required to change your email or phone number.", "danger")
                return redirect("/profile/edit")
            err_kind, err_msg = _check_banned_or_duplicate_identifiers(new_email, new_phone, exclude_user_id=uid)
            if err_kind:
                flash(err_msg, "danger")
                return redirect("/profile/edit")

        if username_changed:
            db.execute(
                """UPDATE users
                   SET username = ?, email = ?, phone = ?, neighborhood = ?, username_changed_at = CURRENT_TIMESTAMP
                   WHERE id = ?""",
                new_username, new_email, new_phone, new_neighborhood, uid,
            )
            session["username"] = new_username
        else:
            db.execute(
                "UPDATE users SET username = ?, email = ?, phone = ?, neighborhood = ? WHERE id = ?",
                new_username, new_email, new_phone, new_neighborhood, uid,
            )
            session["username"] = new_username

        session["neighborhood"] = new_neighborhood
        session["user_loc_name"] = new_neighborhood

        if email_changed:
            _log_security_event(uid, "email_changed")
        if phone_changed:
            _log_security_event(uid, "phone_changed")
        if username_changed:
            _log_security_event(uid, "username_changed")

        flash("Profile details updated successfully.", "success")
        return redirect("/profile/edit")

    rec_rows = db.execute("SELECT COUNT(id) AS cnt FROM recovery_codes WHERE user_id = ? AND used_at IS NULL", uid)
    remaining_codes = rec_rows[0]["cnt"] if rec_rows else 0

    req_rows = db.execute("SELECT COUNT(id) AS cnt FROM posts WHERE user_id = ? AND post_type = 'request'", uid)
    off_rows = db.execute("SELECT COUNT(id) AS cnt FROM posts WHERE user_id = ? AND post_type = 'offer'", uid)
    comp_rows = db.execute(
        """SELECT COUNT(DISTINCT p.id) AS cnt
           FROM posts p LEFT JOIN matches m ON m.post_id = p.id AND m.status = 'accepted'
           WHERE p.status = 'completed' AND (p.user_id = ? OR m.responder_id = ?)""",
        uid, uid,
    )
    rat_rows = db.execute("SELECT AVG(score) AS avg_score, COUNT(id) AS cnt FROM ratings WHERE recipient_id = ?", uid)
    sec_logs = db.execute("SELECT event, created_at FROM security_logs WHERE user_id = ? ORDER BY created_at DESC LIMIT 5", uid)

    return render_template(
        "profile_edit.html",
        user=user,
        can_change_username=can_change_username,
        username_wait_days=username_wait_days,
        remaining_codes=remaining_codes,
        requests_count=req_rows[0]["cnt"] if req_rows else 0,
        offers_count=off_rows[0]["cnt"] if off_rows else 0,
        completed_count=comp_rows[0]["cnt"] if comp_rows else 0,
        avg_rating=round(rat_rows[0]["avg_score"], 1) if rat_rows and rat_rows[0]["avg_score"] else None,
        rating_count=rat_rows[0]["cnt"] if rat_rows else 0,
        security_logs=sec_logs,
    )


@app.route("/profile/password", methods=["POST"])
@login_required
@limiter.limit("10 per hour", key_func=lambda: f"user:{session.get('user_id') or request.remote_addr}")
def profile_change_password():
    """Change user password, invalidate other sessions, and keep current session active."""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    uid = session["user_id"]
    rows = db.execute("SELECT hash, session_version FROM users WHERE id = ?", uid)
    if not rows:
        return redirect("/login")

    current_pw = request.form.get("current_password", "")
    new_pw = request.form.get("new_password", "")
    confirm_pw = request.form.get("confirmation", "")

    if not current_pw or not check_password_hash(rows[0]["hash"], current_pw):
        flash("Current password is incorrect.", "danger")
        return redirect("/profile/edit#change-password")

    ok_pw, pw_err = validate_password_strength(new_pw)
    if not ok_pw:
        flash(pw_err, "danger")
        return redirect("/profile/edit#change-password")

    if new_pw != confirm_pw:
        flash("New passwords do not match.", "danger")
        return redirect("/profile/edit#change-password")

    new_ver = (rows[0].get("session_version") or 1) + 1
    db.execute(
        "UPDATE users SET hash = ?, must_change_password = 0, session_version = ? WHERE id = ?",
        generate_password_hash(new_pw), new_ver, uid,
    )
    session["session_version"] = new_ver
    _log_security_event(uid, "password_changed")
    flash("Password updated. All other active sessions have been signed out.", "success")
    return redirect("/profile/edit")


@app.route("/profile/recovery-codes", methods=["POST"])
@login_required
@limiter.limit("5 per hour", key_func=lambda: f"user:{session.get('user_id') or request.remote_addr}")
def profile_regenerate_codes():
    """Regenerate 8 single-use recovery codes (requires current password)."""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    uid = session["user_id"]
    rows = db.execute("SELECT hash FROM users WHERE id = ?", uid)
    if not rows:
        return redirect("/login")

    current_pw = request.form.get("current_password", "")
    if not current_pw or not check_password_hash(rows[0]["hash"], current_pw):
        flash("Current password is required to regenerate recovery codes.", "danger")
        return redirect("/profile/edit#security")

    plain_codes = _store_recovery_codes(uid)
    session["pending_recovery_codes"] = plain_codes
    _log_security_event(uid, "recovery_codes_regenerated")
    flash("New recovery codes generated! Old codes have been invalidated.", "success")
    return redirect("/recovery-codes")


@app.route("/profile/<username>")
def profile(username):
    """
    Public profile with neighbors-helped counter and average star ratings.
    PRIVACY AUDIT: Strictly excludes phone, email, and exact coordinates.
    """
    users = db.execute(
        "SELECT id, username, neighborhood, bio, is_admin, created_at FROM users WHERE username = ?",
        username
    )
    if not users:
        return render_template("404.html"), 404

    profile_user = users[0]

    helped_rows = db.execute(
        """SELECT COUNT(DISTINCT p.id) AS count
           FROM posts p
           LEFT JOIN matches m ON m.post_id = p.id AND m.status = 'accepted'
           WHERE p.status = 'completed' AND (p.user_id = ? OR m.responder_id = ?)""",
        profile_user["id"], profile_user["id"]
    )
    helped_count = helped_rows[0]["count"] if helped_rows else 0

    rating_stats = db.execute(
        """SELECT AVG(score) AS avg_score, COUNT(id) AS review_count
           FROM ratings
           WHERE recipient_id = ?""",
        profile_user["id"]
    )
    avg_score = round(rating_stats[0]["avg_score"], 1) if (rating_stats and rating_stats[0]["avg_score"]) else None
    review_count = rating_stats[0]["review_count"] if rating_stats else 0

    reviews = db.execute(
        """SELECT r.*, u.username AS rater_username, p.title AS post_title
           FROM ratings r
           JOIN users u ON u.id = r.rater_id
           JOIN posts p ON p.id = r.post_id
           WHERE r.recipient_id = ?
           ORDER BY r.created_at DESC""",
        profile_user["id"]
    )

    active_posts = db.execute(
        """SELECT p.*, c.name AS category, c.icon AS category_icon
           FROM posts p
           JOIN categories c ON c.id = p.category_id
           WHERE p.user_id = ? AND p.status = 'open' AND p.is_hidden = 0 AND p.is_flagged = 0
           ORDER BY p.created_at DESC""",
        profile_user["id"]
    )

    return render_template(
        "profile.html",
        profile_user=profile_user,
        helped_count=helped_count,
        avg_score=avg_score,
        review_count=review_count,
        reviews=reviews,
        active_posts=active_posts
    )


# ==============================================================================
# MODERATION & REPORTS
# ==============================================================================
@app.route("/post/<int:post_id>/report", methods=["POST"])
@login_required
@limiter.limit("5 per minute")
def report_post(post_id):
    """Report a post for moderation review"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    reason = request.form.get("reason", "").strip()
    if not reason or len(reason) > 500:
        return apology("A valid reason under 500 characters is required to report a post", 400)

    try:
        db.execute(
            """INSERT INTO reports (post_id, reporter_id, reason)
               VALUES (?, ?, ?)""",
            post_id, session["user_id"], reason
        )
        # Mark post as flagged for moderator review
        db.execute("UPDATE posts SET is_flagged = 1 WHERE id = ?", post_id)
        flash("Thank you for reporting. Our Resident Welfare moderation team has been alerted.", "info")
    except Exception:
        flash("You have already reported this post.", "warning")

    return redirect(f"/post/{post_id}")


@app.route("/admin/reports")
@admin_required
def admin_reports():
    """Admin moderation review page with dismiss, remove, and ban actions"""
    reports = db.execute(
        """SELECT r.id AS report_id, r.reason, r.created_at,
                  p.id AS post_id, p.title AS post_title, p.neighborhood, p.is_hidden, p.is_flagged,
                  u_author.id AS author_id, u_author.username AS author_username, u_author.is_banned AS author_is_banned,
                  u_reporter.username AS reporter_username
           FROM reports r
           JOIN posts p ON p.id = r.post_id
           JOIN users u_author ON u_author.id = p.user_id
           JOIN users u_reporter ON u_reporter.id = r.reporter_id
           ORDER BY r.created_at DESC"""
    )
    return render_template("admin_reports.html", reports=reports)


def _log_admin_action(action, target_type, target_id, reason=None):
    """Persist an immutable audit trail entry for admin moderation actions."""
    admin_id = session.get("user_id")
    if not admin_id:
        return
    try:
        db.execute(
            "INSERT INTO admin_audit_logs (admin_id, action, target_type, target_id, reason) VALUES (?, ?, ?, ?, ?)",
            admin_id, action, target_type, target_id, reason,
        )
    except Exception as exc:
        app.logger.warning("Failed to write admin audit log: %s", exc)


@app.route("/admin/report/<int:report_id>/dismiss", methods=["POST"])
@admin_required
def admin_dismiss_report(report_id):
    """Dismiss a report and restore post if flagged"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    report_rows = db.execute("SELECT post_id FROM reports WHERE id = ?", report_id)
    if report_rows:
        post_id = report_rows[0]["post_id"]
        db.execute("UPDATE posts SET is_flagged = 0 WHERE id = ?", post_id)
        db.execute("DELETE FROM reports WHERE id = ?", report_id)
        _log_admin_action("dismiss_report", "report", report_id, f"post_id={post_id}")
        flash("Report dismissed. Post has been cleared.", "success")
    return redirect("/admin/reports")


@app.route("/admin/post/<int:post_id>/hide", methods=["POST"])
@admin_required
def admin_hide_post(post_id):
    """Admin hide a post from feeds"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    db.execute("UPDATE posts SET is_hidden = 1 WHERE id = ?", post_id)
    _log_admin_action("hide_post", "post", post_id)
    flash(f"Post #{post_id} has been hidden from all mohalla feeds.", "success")
    return redirect("/admin/reports")


@app.route("/admin/post/<int:post_id>/unhide", methods=["POST"])
@admin_required
def admin_unhide_post(post_id):
    """Admin unhide a post"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    db.execute("UPDATE posts SET is_hidden = 0, is_flagged = 0 WHERE id = ?", post_id)
    _log_admin_action("unhide_post", "post", post_id)
    flash(f"Post #{post_id} has been restored to visible status.", "success")
    return redirect("/admin/reports")


@app.route("/admin/post/<int:post_id>/delete", methods=["POST"])
@admin_required
def admin_delete_post(post_id):
    """Admin delete a post permanently"""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    db.execute("DELETE FROM posts WHERE id = ?", post_id)
    _log_admin_action("delete_post", "post", post_id)
    flash(f"Post #{post_id} permanently removed.", "success")
    return redirect("/admin/reports")


@app.route("/admin/user/<int:user_id>/ban", methods=["POST"])
@admin_required
def admin_ban_user(user_id):
    """Admin ban a user and store HMAC hashes of their email/phone in banned_identifiers."""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    user_rows = db.execute("SELECT id, email, phone FROM users WHERE id = ?", user_id)
    if user_rows:
        u = user_rows[0]
        norm_em = normalize_email(u.get("email"))
        norm_ph = normalize_phone(u.get("phone"))
        if norm_em:
            em_hash = hmac_identifier(norm_em, app.secret_key)
            if not db.execute("SELECT id FROM banned_identifiers WHERE identifier_type = 'email' AND identifier_hash = ?", em_hash):
                db.execute("INSERT INTO banned_identifiers (user_id, identifier_type, identifier_hash) VALUES (?, 'email', ?)", user_id, em_hash)
        if norm_ph and len(norm_ph) >= 10:
            ph_hash = hmac_identifier(norm_ph, app.secret_key)
            if not db.execute("SELECT id FROM banned_identifiers WHERE identifier_type = 'phone' AND identifier_hash = ?", ph_hash):
                db.execute("INSERT INTO banned_identifiers (user_id, identifier_type, identifier_hash) VALUES (?, 'phone', ?)", user_id, ph_hash)

    db.execute("UPDATE users SET is_banned = 1, session_version = COALESCE(session_version, 1) + 1 WHERE id = ?", user_id)
    db.execute("UPDATE posts SET is_hidden = 1 WHERE user_id = ?", user_id)
    _log_admin_action("ban_user", "user", user_id)
    flash(f"User #{user_id} has been suspended and their posts hidden.", "warning")
    return redirect("/admin/reports")


@app.route("/admin/user/<int:user_id>/unban", methods=["POST"])
@admin_required
def admin_unban_user(user_id):
    """Admin unban a user and remove their banned identifier hashes."""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    db.execute("UPDATE users SET is_banned = 0 WHERE id = ?", user_id)
    db.execute("DELETE FROM banned_identifiers WHERE user_id = ?", user_id)
    _log_admin_action("unban_user", "user", user_id)
    flash(f"User #{user_id} has been unbanned.", "success")
    return redirect("/admin/reports")


@app.route("/admin/user/<int:user_id>/reset-password", methods=["POST"])
@admin_required
def admin_reset_user_password(user_id):
    """Admin-assisted fallback password reset with forced password change at next login."""
    if not verify_csrf():
        return apology("Invalid security token", 400)

    rows = db.execute("SELECT id, username FROM users WHERE id = ?", user_id)
    if not rows:
        return apology("User not found", 404)

    temp_pw = secrets.token_urlsafe(9) + "A1"
    db.execute(
        """UPDATE users
           SET hash = ?, must_change_password = 1, failed_login_count = 0, locked_until = NULL,
               session_version = COALESCE(session_version, 1) + 1
           WHERE id = ?""",
        generate_password_hash(temp_pw), user_id,
    )
    _log_admin_action("admin_reset_password", "user", user_id)
    _log_security_event(user_id, "admin_password_reset", f"by admin_id={session['user_id']}")
    flash(f"Temporary password for {rows[0]['username']}: {temp_pw} (user must change it on next login).", "info")
    return redirect("/admin/reports")


# ==============================================================================
# CUSTOM ERROR HANDLERS (404, 500)
# ==============================================================================
@app.errorhandler(403)
def forbidden(e):
    return render_template("403.html"), 403


@app.errorhandler(404)
def not_found_error(error):
    return render_template("404.html"), 404

@app.errorhandler(429)
def too_many_requests(e):
    return render_template("429.html"), 429


@app.errorhandler(500)
def internal_error(error):
    return render_template("500.html"), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
