"""
NeighborGrid Unit & Integration Test Suite (Davangere Edition).
Self-contained fixtures: makes no assumptions about seeded demo data.
"""

import uuid
import pytest
from werkzeug.security import generate_password_hash
from helpers import (
    check_commercial_content, check_private_address, jitter_coordinate,
    is_safe_url
)
from config import is_within_service_area, DEFAULT_CENTER
from app import app, db, haversine_km


@pytest.fixture
def client():
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    with app.test_client() as client:
        yield client


def _create_user(prefix="u", is_admin=0):
    uid_tag = uuid.uuid4().hex[:8]
    username = f"{prefix}_{uid_tag}"
    email = f"{username}@example.com"
    phone = f"+91 90000 {uid_tag[:5]}"
    pw_hash = generate_password_hash("password123")
    user_id = db.execute(
        """INSERT INTO users (username, email, hash, neighborhood, pincode, phone, latitude, longitude, is_admin)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        username, email, pw_hash, "Vidyanagar, Davangere", "577005", phone,
        14.4535, 75.9180, is_admin
    )
    return {"id": user_id, "username": username, "email": email, "phone": phone}


def _create_post(user_id, status="open"):
    cat_id = db.execute("SELECT id FROM categories LIMIT 1")[0]["id"]
    return db.execute(
        """INSERT INTO posts (user_id, post_type, category_id, title, description, urgency, neighborhood, location_details, latitude, longitude, status)
           VALUES (?, 'request', ?, 'Need a 6-step ladder', 'Need for 2 hours near Bapuji College', 'standard', 'Vidyanagar, Davangere', 'Bapuji College Gate', 14.4550, 75.9190, ?)""",
        user_id, cat_id, status
    )


# ==============================================================================
# 1. COMMERCIAL CONTENT & ADDRESS FILTERS
# ==============================================================================
def test_commercial_filter_blocks_currency_and_selling():
    assert check_commercial_content("Water Purifier for Rs 6500", "Good condition")[0] is True
    assert check_commercial_content("Selling bicycle ₹2000", "fixed price")[0] is True
    assert check_commercial_content("Cycle bechni hai", "achhi condition")[0] is True
    assert check_commercial_content("Iski kimat 500 rupaye", "fixed")[0] is True
    assert check_commercial_content("Daam 200 rupees", "urgent")[0] is True


def test_commercial_filter_permits_genuine_mutual_aid():
    is_comm, term = check_commercial_content(
        "Need a 6-step aluminum ladder",
        "Will return promptly after ceiling fan cleaning in Vidyanagar."
    )
    assert is_comm is False
    assert term is None


def test_private_address_detection():
    assert check_private_address("Flat 402, Sunshine Apartments")[0] is True
    assert check_private_address("House No. 12, 4th Cross")[0] is True
    assert check_private_address("#42, 2nd Main Road")[0] is True
    assert check_private_address("Near Bapuji College Gate")[0] is False
    assert check_private_address("Rotary Park Gate, PJ Extension")[0] is False


# ==============================================================================
# 2. DAVANGERE SERVICE AREA, HAVERSINE & JITTER
# ==============================================================================
def test_davangere_service_bounds():
    assert is_within_service_area(DEFAULT_CENTER["lat"], DEFAULT_CENTER["lng"]) is True
    assert is_within_service_area(14.4535, 75.9180) is True
    # Outside Davangere (e.g. Bengaluru or Delhi)
    assert is_within_service_area(12.9716, 77.5946) is False
    assert is_within_service_area(28.6139, 77.2090) is False


def test_out_of_area_coordinates_rejected_on_register_and_post(client):
    # Register with out-of-area coordinates
    client.get("/register")
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok"
    res = client.post("/register", data={
        "csrf_token": "tok",
        "username": f"out_{uuid.uuid4().hex[:6]}",
        "email": f"out_{uuid.uuid4().hex[:6]}@example.com",
        "neighborhood": "Vidyanagar, Davangere",
        "password": "password123",
        "confirmation": "password123",
        "latitude": "12.9716",
        "longitude": "77.5946",
    })
    assert res.status_code == 400
    assert b"Davangere" in res.data

    # Post creation with out-of-area coordinates
    u = _create_user("dvg")
    with client.session_transaction() as sess:
        sess["user_id"] = u["id"]
        sess["username"] = u["username"]
        sess["is_admin"] = 0
        sess["csrf_token"] = "tok"
    res2 = client.post("/post/new", data={
        "csrf_token": "tok",
        "post_type": "request",
        "category_id": "1",
        "title": "Need a ladder",
        "description": "For 2 hours",
        "location_details": "Near Rotary Park",
        "neighborhood": "Vidyanagar, Davangere",
        "latitude": "12.9716",
        "longitude": "77.5946",
    })
    assert res2.status_code == 400
    assert b"Davangere" in res2.data


def test_haversine_and_jitter():
    dist = haversine_km(14.4535, 75.9180, 14.4645, 75.9280)
    assert dist is not None
    assert 1.0 <= dist <= 2.5
    assert haversine_km(14.4644, 75.9218, 14.4644, 75.9218) == 0.0
    j_lat = jitter_coordinate(14.4644)
    assert abs(j_lat - 14.4644) <= 0.003


def test_is_safe_url():
    with app.test_request_context("/"):
        assert is_safe_url("/post/1") is True
        assert is_safe_url("https://malicious.com") is False
        assert is_safe_url("//malicious.com") is False


# ==============================================================================
# 3. AUTHENTICATION: REGISTER, LOGIN, UNIQUENESS, LEGACY USERS, REMOVED ROUTES
# ==============================================================================
def test_username_case_insensitive_uniqueness(client):
    u = _create_user("CaseTest")
    client.get("/register")
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok"
    res = client.post("/register", data={
        "csrf_token": "tok",
        "username": u["username"].upper(),
        "email": f"other_{uuid.uuid4().hex[:6]}@example.com",
        "neighborhood": "Vidyanagar, Davangere",
        "password": "password123",
        "confirmation": "password123",
    })
    assert res.status_code == 400
    assert b"already registered" in res.data


def test_register_then_login_immediately(client):
    uname = f"fresh_{uuid.uuid4().hex[:6]}"
    client.get("/register")
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok"

    # Register -> logs in immediately (no email verification)
    res = client.post("/register", data={
        "csrf_token": "tok",
        "username": uname,
        "email": f"{uname}@example.com",
        "neighborhood": "Vidyanagar, Davangere",
        "password": "password123",
        "confirmation": "password123",
    })
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/")

    # Log out and log back in immediately
    client.get("/logout")
    client.get("/login")
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok"
    res2 = client.post("/login", data={
        "csrf_token": "tok",
        "username": uname,
        "password": "password123",
    })
    assert res2.status_code == 302
    assert res2.headers["Location"].endswith("/")


def test_wrong_password_rejected(client):
    u = _create_user("wpw")
    client.get("/login")
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok"
    res = client.post("/login", data={
        "csrf_token": "tok",
        "username": u["username"],
        "password": "wrongpassword",
    })
    assert res.status_code == 403


def test_legacy_unverified_user_can_still_login(client):
    u = _create_user("legacy")
    # Simulate legacy row with email_verified = 0 if column exists
    try:
        db.execute("UPDATE users SET email_verified = 0 WHERE id = ?", u["id"])
    except Exception:
        pass

    client.get("/login")
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok"
    res = client.post("/login", data={
        "csrf_token": "tok",
        "username": u["username"],
        "password": "password123",
    })
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/")


def test_removed_otp_routes_return_404(client):
    assert client.get("/verify-email").status_code == 404
    assert client.post("/resend-otp").status_code == 404
    assert client.get("/forgot-password").status_code == 404
    assert client.get("/reset-password").status_code == 404


# ==============================================================================
# 4. PRIVACY, AUTHORIZATION & LIVE POLLING
# ==============================================================================
def test_second_user_cannot_see_first_users_email_or_phone(client):
    u1 = _create_user("priv1")
    u2 = _create_user("priv2")
    pid = _create_post(u1["id"])
    mid = db.execute("INSERT INTO matches (post_id, responder_id, message, status) VALUES (?, ?, 'I can help', 'accepted')", pid, u2["id"])
    db.execute("UPDATE posts SET status = 'in_progress' WHERE id = ?", pid)

    with client.session_transaction() as sess:
        sess["user_id"] = u2["id"]
        sess["username"] = u2["username"]
        sess["is_admin"] = 0
        sess["csrf_token"] = "tok"

    # Post detail HTML must not contain u1's email or phone
    res_post = client.get(f"/post/{pid}")
    assert res_post.status_code == 200
    assert u1["email"].encode() not in res_post.data
    assert u1["phone"].encode() not in res_post.data

    # Public profile HTML must not contain u1's email or phone
    res_prof = client.get(f"/profile/{u1['username']}")
    assert res_prof.status_code == 200
    assert u1["email"].encode() not in res_prof.data
    assert u1["phone"].encode() not in res_prof.data

    # JSON endpoints must not contain email or phone
    res_upd = client.get("/api/posts/updates?since=2020-01-01 00:00:00")
    assert res_upd.status_code == 200
    assert u1["email"].encode() not in res_upd.data
    assert u1["phone"].encode() not in res_upd.data


def test_non_participant_gets_403_on_chat(client):
    u1 = _create_user("own")
    u2 = _create_user("hlp")
    u3 = _create_user("stranger")
    pid = _create_post(u1["id"], status="in_progress")
    db.execute("INSERT INTO matches (post_id, responder_id, message, status) VALUES (?, ?, 'Helping', 'accepted')", pid, u2["id"])

    with client.session_transaction() as sess:
        sess["user_id"] = u3["id"]
        sess["username"] = u3["username"]
        sess["is_admin"] = 0
        sess["csrf_token"] = "tok"

    assert client.get(f"/api/threads/{pid}/messages").status_code == 403
    assert client.post(f"/post/{pid}/messages", data={"csrf_token": "tok", "content": "hi"}).status_code == 403


def test_non_owner_gets_403_on_edit_delete_accept(client):
    u1 = _create_user("owner")
    u2 = _create_user("other")
    pid = _create_post(u1["id"])
    mid = db.execute("INSERT INTO matches (post_id, responder_id, message, status) VALUES (?, ?, 'Offer', 'pending')", pid, u2["id"])

    with client.session_transaction() as sess:
        sess["user_id"] = u2["id"]
        sess["username"] = u2["username"]
        sess["is_admin"] = 0
        sess["csrf_token"] = "tok"

    assert client.get(f"/post/{pid}/edit").status_code == 403
    assert client.post(f"/post/{pid}/delete", data={"csrf_token": "tok"}).status_code == 403
    assert client.post(f"/match/{mid}/accept", data={"csrf_token": "tok"}).status_code == 403


def test_health_endpoint(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json["status"] == "healthy"


def test_healthz_endpoint(client):
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json["status"] == "ok"
    assert res.json["db"] == "connected"


def test_stale_session_clears_and_redirects(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 99999999
        sess["username"] = "ghost_user"
    res = client.get("/dashboard", follow_redirects=False)
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]


def test_idempotent_init_db():
    from init_db import init_db
    init_db()
    init_db()


def test_custom_error_pages(client):
    res_404 = client.get("/nonexistent-page-xyz-123")
    assert res_404.status_code == 404
    assert b"404" in res_404.data

    u = _create_user("nonadmin", is_admin=0)
    with client.session_transaction() as sess:
        sess["user_id"] = u["id"]
        sess["username"] = u["username"]
        sess["is_admin"] = 0
    res_403 = client.get("/admin/reports")
    assert res_403.status_code == 403
    assert b"403" in res_403.data


def test_map_page_and_post_detail_map_and_chat_ui(client):
    # Dedicated /map page works even with 0 or more posts
    res_map = client.get("/map")
    assert res_map.status_code == 200
    assert b"fullMohallaMap" in res_map.data

    # Post detail has Leaflet map, Private badge (not Encrypted), and UTC Z timestamps
    u1 = _create_user("chat1")
    u2 = _create_user("chat2")
    pid = _create_post(u1["id"], status="in_progress")
    db.execute("INSERT INTO matches (post_id, responder_id, message, status) VALUES (?, ?, 'Helping', 'accepted')", pid, u2["id"])
    db.execute("INSERT INTO messages (post_id, sender_id, receiver_id, content) VALUES (?, ?, ?, 'Hello neighbor')", pid, u1["id"], u2["id"])

    with client.session_transaction() as sess:
        sess["user_id"] = u2["id"]
        sess["username"] = u2["username"]
        sess["is_admin"] = 0
        sess["csrf_token"] = "tok"

    res_post = client.get(f"/post/{pid}")
    assert res_post.status_code == 200
    assert b"postMap" in res_post.data
    assert b"Private &middot; Only visible to you two" in res_post.data
    assert b"Encrypted" not in res_post.data
    assert b'class="local-time"' in res_post.data
    assert b'Z" title="' in res_post.data


def test_landing_and_feed_routes(client):
    res_home = client.get("/")
    assert res_home.status_code == 200
    assert b"Your neighbours are your best infrastructure" in res_home.data
    assert b"mobileLogoutLink" not in res_home.data

    res_feed = client.get("/feed")
    assert res_feed.status_code == 200
    assert b"Nearby Community Posts" in res_feed.data

    u = _create_user("landinguser")
    with client.session_transaction() as sess:
        sess["user_id"] = u["id"]
        sess["username"] = u["username"]
        sess["is_admin"] = 0
        sess["csrf_token"] = "tok"

    res_auth_home = client.get("/")
    assert res_auth_home.status_code == 200
    assert b"Nearby Community Posts" in res_auth_home.data
    assert b"mobileLogoutLink" in res_auth_home.data


def test_security_headers_request_id_and_healthz_latency(client):
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json["status"] == "ok"
    assert res.json["db"] == "connected"
    assert isinstance(res.json["db_latency_ms"], (int, float))
    assert res.headers.get("X-Request-ID")
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "Content-Security-Policy" in res.headers


def test_admin_audit_log_recorded_on_moderation(client):
    admin = _create_user("audit_admin", is_admin=1)
    author = _create_user("audit_author")
    pid = _create_post(author["id"])

    with client.session_transaction() as sess:
        sess["user_id"] = admin["id"]
        sess["username"] = admin["username"]
        sess["is_admin"] = 1
        sess["csrf_token"] = "tok"

    res = client.post(f"/admin/post/{pid}/hide", data={"csrf_token": "tok"})
    assert res.status_code in (302, 200)
    logs = db.execute(
        "SELECT * FROM admin_audit_logs WHERE admin_id = ? AND target_id = ? AND action = 'hide_post'",
        admin["id"], pid,
    )
    assert len(logs) == 1
    assert logs[0]["target_type"] == "post"
