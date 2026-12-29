"""
NeighborGrid Unit & Integration Test Suite (Davangere Edition).
Self-contained fixtures: makes no assumptions about seeded demo data.

AI Citation (CS50x Final Project): Automated pytest suite expanded with assistance from Google Antigravity / Gemini.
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
    assert res.headers["Location"].endswith("/recovery-codes")

    # Log out via POST with CSRF and log back in immediately
    client.post("/logout", data={"csrf_token": "tok"})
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
    assert client.get("/reset-password").status_code == 404
    assert client.get("/forgot-password").status_code == 200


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
    assert b"your best infrastructure" in res_home.data
    assert b"mobileLogoutLink" not in res_home.data

    res_feed = client.get("/feed")
    assert res_feed.status_code == 200
    assert b"Community Posts" in res_feed.data

    u = _create_user("landinguser")
    with client.session_transaction() as sess:
        sess["user_id"] = u["id"]
        sess["username"] = u["username"]
        sess["is_admin"] = 0
        sess["csrf_token"] = "tok"

    res_auth_home = client.get("/")
    assert res_auth_home.status_code == 200
    assert b"Community Posts" in res_auth_home.data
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


def test_repost_protections(client):
    owner = _create_user("rep_owner")
    other = _create_user("rep_other")
    pid_open = _create_post(owner["id"], status="open")
    pid_done = _create_post(owner["id"], status="completed")

    with client.session_transaction() as sess:
        sess["user_id"] = other["id"]
        sess["username"] = other["username"]
        sess["is_admin"] = 0
        sess["session_version"] = 1
        sess["csrf_token"] = "tok"
    assert client.post(f"/post/{pid_open}/repost", data={"csrf_token": "tok"}).status_code == 403

    with client.session_transaction() as sess:
        sess["user_id"] = owner["id"]
        sess["username"] = owner["username"]
        sess["is_admin"] = 0
        sess["session_version"] = 1
        sess["csrf_token"] = "tok"

    assert client.post(f"/post/{pid_done}/repost", data={"csrf_token": "tok"}).status_code == 409
    res_ok = client.post(f"/post/{pid_open}/repost", data={"csrf_token": "tok"})
    assert res_ok.status_code == 302
    assert client.post(f"/post/{pid_open}/repost", data={"csrf_token": "tok"}).status_code == 409


def test_account_lockout_after_5_failed_logins(client):
    u = _create_user("lockout")
    env = {"REMOTE_ADDR": "10.10.10.55"}
    db.execute("DELETE FROM ip_rate_limits WHERE ip_address = ?", "10.10.10.55")
    client.get("/login", environ_base=env)
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok"
    for _ in range(5):
        r = client.post(
            "/login",
            data={"csrf_token": "tok", "username": u["username"], "password": "wrongpassword"},
            environ_base=env,
        )
        assert r.status_code == 403
    # 6th attempt even with right password is locked out
    r_locked = client.post(
        "/login",
        data={"csrf_token": "tok", "username": u["username"], "password": "password123"},
        environ_base=env,
    )
    assert r_locked.status_code == 403
    row = db.execute("SELECT failed_login_count, locked_until FROM users WHERE id = ?", u["id"])[0]
    assert row["failed_login_count"] >= 5
    assert row["locked_until"] is not None


def test_recovery_codes_and_forgot_password(client):
    uname = f"rec_{uuid.uuid4().hex[:6]}"
    client.get("/register")
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok"
    res = client.post("/register", data={
        "csrf_token": "tok",
        "username": uname,
        "email": f"{uname}@example.com",
        "neighborhood": "Vidyanagar, Davangere",
        "password": "password123",
        "confirmation": "password123",
    })
    assert res.status_code == 302
    with client.session_transaction() as sess:
        codes = sess.get("pending_recovery_codes")
        reg_csrf = sess.get("csrf_token")
    assert codes and len(codes) == 8

    r_out = client.post("/logout", data={"csrf_token": reg_csrf})
    assert r_out.status_code == 302
    client.get("/forgot-password")
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok"
    r_reset = client.post("/forgot-password", data={
        "csrf_token": "tok",
        "username": uname,
        "recovery_code": codes[0],
        "password": "NewPassword99",
        "confirmation": "NewPassword99",
    })
    assert r_reset.status_code == 302
    # Reusing the same code fails
    r_reuse = client.post("/forgot-password", data={
        "csrf_token": "tok",
        "username": uname,
        "recovery_code": codes[0],
        "password": "NewPassword88",
        "confirmation": "NewPassword88",
    })
    assert r_reuse.status_code == 403


def test_banned_user_identifiers_blocked_and_unban(client):
    admin = _create_user("ban_adm", is_admin=1)
    bad = _create_user("bad_usr")
    bad_email = f"b.a.d.{uuid.uuid4().hex[:5]}@gmail.com"
    db.execute("UPDATE users SET email = ? WHERE id = ?", bad_email, bad["id"])

    with client.session_transaction() as sess:
        sess["user_id"] = admin["id"]
        sess["username"] = admin["username"]
        sess["is_admin"] = 1
        sess["session_version"] = 1
        sess["csrf_token"] = "tok"

    client.post(f"/admin/user/{bad['id']}/ban", data={"csrf_token": "tok"})
    client.post("/logout", data={"csrf_token": "tok"})

    # Attempt re-registration with normalized Gmail +tag variant
    client.get("/register")
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok"
    local, dom = bad_email.split("@")
    variant_email = local.replace(".", "") + "+spam@" + dom
    r_ban = client.post("/register", data={
        "csrf_token": "tok",
        "username": f"new_{uuid.uuid4().hex[:6]}",
        "email": variant_email,
        "neighborhood": "Vidyanagar, Davangere",
        "password": "Password123",
        "confirmation": "Password123",
    })
    assert r_ban.status_code == 403


def test_logout_post_only_with_csrf_and_strict_csp(client):
    assert client.get("/logout").status_code == 405
    res = client.get("/")
    csp = res.headers.get("Content-Security-Policy", "")
    assert "object-src 'none'" in csp
    script_src = [p for p in csp.split(";") if "script-src" in p][0]
    assert "'unsafe-inline'" not in script_src


def test_profile_edit_and_password_change(client):
    u = _create_user("prof")
    with client.session_transaction() as sess:
        sess["user_id"] = u["id"]
        sess["username"] = u["username"]
        sess["is_admin"] = 0
        sess["session_version"] = 1
        sess["csrf_token"] = "tok"

    r_get = client.get("/profile/edit")
    assert r_get.status_code == 200
    assert b"Account Details" in r_get.data

    r_upd = client.post("/profile/edit", data={
        "csrf_token": "tok",
        "username": u["username"],
        "email": u["email"],
        "phone": u["phone"],
        "neighborhood": "MCC A Block, Davangere",
    })
    assert r_upd.status_code == 302
    row = db.execute("SELECT neighborhood FROM users WHERE id = ?", u["id"])[0]
    assert row["neighborhood"] == "MCC A Block, Davangere"

    r_pw = client.post("/profile/password", data={
        "csrf_token": "tok",
        "current_password": "password123",
        "new_password": "UpdatedPass99",
        "confirmation": "UpdatedPass99",
    })
    assert r_pw.status_code == 302
    assert client.get("/profile/edit").status_code == 200


def test_register_duplicate_preserves_form_and_shows_inline_error(client):
    u = _create_user("dupcheck")
    env = {"REMOTE_ADDR": "10.10.10.88"}
    client.get("/register", environ_base=env)
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok"

    res = client.post("/register", data={
        "csrf_token": "tok",
        "username": u["username"],
        "email": "fresh_unused@example.com",
        "neighborhood": "SS Layout, Davangere",
        "pincode": "577005",
        "password": "Password123",
        "confirmation": "Password123",
    }, environ_base=env)
    assert res.status_code == 400
    assert b"Create an Account" in res.data
    assert b"already registered" in res.data
    assert b"fresh_unused@example.com" in res.data


def test_new_post_inline_validation_and_locality_coords_fallback(client):
    u = _create_user("postval")
    cat_id = db.execute("SELECT id FROM categories LIMIT 1")[0]["id"]
    with client.session_transaction() as sess:
        sess["user_id"] = u["id"]
        sess["username"] = u["username"]
        sess["neighborhood"] = "Vidyanagar, Davangere"
        sess["is_admin"] = 0
        sess["session_version"] = 1
        sess["csrf_token"] = "tok"

    # Commercial attempt stays on /post/new (400) with form data preserved
    res_comm = client.post("/post/new", data={
        "csrf_token": "tok",
        "post_type": "request",
        "category_id": str(cat_id),
        "urgency": "standard",
        "title": "Ladder for Rs 500",
        "description": "Need for weekend work",
        "location_details": "Bapuji College Gate",
        "neighborhood": "Vidyanagar, Davangere",
    })
    assert res_comm.status_code == 400
    assert b"Create a Post" in res_comm.data
    assert b"Ladder for Rs 500" in res_comm.data

    # Residential address stays on /post/new (400) with form data preserved
    res_addr = client.post("/post/new", data={
        "csrf_token": "tok",
        "post_type": "request",
        "category_id": str(cat_id),
        "urgency": "standard",
        "title": "Need a 6-step ladder",
        "description": "Need for 2 hours",
        "location_details": "Flat 402",
        "neighborhood": "Vidyanagar, Davangere",
    })
    assert res_addr.status_code == 400
    assert b"Flat 402" in res_addr.data

    # Valid submission without manual GPS auto-inherits selected Davangere locality coords
    res_ok = client.post("/post/new", data={
        "csrf_token": "tok",
        "post_type": "request",
        "category_id": str(cat_id),
        "urgency": "standard",
        "title": "Need a 6-step ladder",
        "description": "Need for 2 hours near college",
        "location_details": "Bapuji College Gate",
        "neighborhood": "Vidyanagar, Davangere",
    })
    assert res_ok.status_code == 302
    created = db.execute("SELECT latitude, longitude FROM posts WHERE user_id = ? ORDER BY id DESC LIMIT 1", u["id"])[0]
    assert created["latitude"] is not None and created["longitude"] is not None


def test_seed_demo_if_empty_is_idempotent():
    from seed import seed_demo_if_empty
    active = db.execute(
        """SELECT COUNT(id) AS cnt FROM posts
           WHERE status = 'open' AND is_hidden = 0 AND is_flagged = 0
             AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
             AND created_at >= datetime('now', '-14 days')"""
    )[0]["cnt"]
    if active == 0:
        assert seed_demo_if_empty(db) is True
    assert seed_demo_if_empty(db) is False


def test_one_time_user_reset_migration_preserves_future_users(tmp_path, monkeypatch):
    import sqlite3
    from init_db import init_db, RESET_MIGRATION_NAME
    from db_helper import SQL
    from seed import seed_demo_if_empty

    db_file = tmp_path / "reset_lifecycle.db"
    conn = sqlite3.connect(str(db_file))
    with open("schema.sql", "r", encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.execute(
        """INSERT INTO users (username, email, hash, neighborhood, pincode)
           VALUES ('old_real_user', 'oldreal@example.com', 'hash123', 'Vidyanagar, Davangere', '577005')"""
    )
    old_uid = conn.execute("SELECT id FROM users WHERE username = 'old_real_user'").fetchone()[0]
    cat_id = conn.execute("SELECT id FROM categories LIMIT 1").fetchone()[0]
    conn.execute(
        """INSERT INTO posts (user_id, post_type, category_id, title, description, neighborhood)
           VALUES (?, 'request', ?, 'Old user post', 'Should be cleared once', 'Vidyanagar, Davangere')""",
        (old_uid, cat_id),
    )
    conn.commit()
    conn.close()

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(db_file))

    # First startup boot: migration wipes old real users/posts and records marker
    init_db()
    test_db = SQL(f"sqlite:///{db_file}")
    assert test_db.execute("SELECT COUNT(id) AS c FROM users")[0]["c"] == 0
    assert test_db.execute("SELECT COUNT(id) AS c FROM posts")[0]["c"] == 0
    assert test_db.execute(
        "SELECT COUNT(name) AS c FROM schema_migrations WHERE name = ?", RESET_MIGRATION_NAME
    )[0]["c"] == 1

    # Demo seeding creates the 5 demo accounts and 8 Davangere demo posts
    assert seed_demo_if_empty(test_db) is True
    assert test_db.execute("SELECT COUNT(id) AS c FROM posts")[0]["c"] == 8

    # New user signs up after deploy
    test_db.execute(
        """INSERT INTO users (username, email, hash, neighborhood, pincode)
           VALUES ('fresh_user', 'fresh@example.com', 'hash456', 'PJ Extension, Davangere', '577002')"""
    )

    # Subsequent restarts/deploys must NOT wipe future users
    init_db()
    assert seed_demo_if_empty(test_db) is False
    assert test_db.execute(
        "SELECT COUNT(id) AS c FROM users WHERE username = 'fresh_user'"
    )[0]["c"] == 1
    assert test_db.execute("SELECT COUNT(id) AS c FROM posts")[0]["c"] == 8
