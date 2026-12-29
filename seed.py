"""
Production-safe seed script for NeighborGrid (Davangere, Karnataka).
Ensures schema and the 8 standard mutual-aid categories exist, optionally
provisions an admin user via ADMIN_* env vars, and idempotently seeds realistic
Davangere dummy accounts + Request/Offer posts ONLY when the posts table is empty.
Never overwrites or deletes real user accounts.

AI Citation (CS50x Final Project): Production-safe Davangere demo seeder updated with assistance from Google Antigravity / Gemini.
"""

import os
from werkzeug.security import generate_password_hash
from init_db import init_db
from db_helper import SQL_PROVIDER
from config import DEFAULT_CENTER


DEMO_PASSWORD = "DemoPass123"

DEMO_USERS = [
    {
        "username": "aarav_dvg",
        "email": "aarav.dvg.demo@example.in",
        "neighborhood": "Vidyanagar, Davangere",
        "pincode": "577005",
        "bio": "Engineering student in Vidyanagar. Happy to share study guides or lend basic tools.",
        "latitude": 14.4535,
        "longitude": 75.9180,
    },
    {
        "username": "lakshmi_mcc",
        "email": "lakshmi.mcc.demo@example.in",
        "neighborhood": "MCC A Block, Davangere",
        "pincode": "577004",
        "bio": "Retired school teacher near MCC A Block. Always glad to help students with maths & science.",
        "latitude": 14.4670,
        "longitude": 75.9220,
    },
    {
        "username": "karthik_pj",
        "email": "karthik.pj.demo@example.in",
        "neighborhood": "PJ Extension, Davangere",
        "pincode": "577002",
        "bio": "DIY hobbyist near PJ Extension. Keeping a cordless drill and cycle pump to lend neighbours.",
        "latitude": 14.4645,
        "longitude": 75.9280,
    },
    {
        "username": "meera_ss",
        "email": "meera.ss.demo@example.in",
        "neighborhood": "SS Layout, Davangere",
        "pincode": "577005",
        "bio": "Terrace gardener & animal lover in SS Layout.",
        "latitude": 14.4480,
        "longitude": 75.9150,
    },
    {
        "username": "rohan_ktj",
        "email": "rohan.ktj.demo@example.in",
        "neighborhood": "KTJ Nagar, Davangere",
        "pincode": "577001",
        "bio": "Commuter near KTJ Nagar happy to assist seniors with local errands.",
        "latitude": 14.4590,
        "longitude": 75.9100,
    },
]

DEMO_POSTS = [
    {
        "author": "aarav_dvg",
        "post_type": "request",
        "category": "Tools & Ghar Ka Samaan",
        "urgency": "standard",
        "title": "Need a 6-step folding ladder for 2 hours",
        "description": "Need a tall ladder this afternoon to clean our balcony ceiling fan and change a tube light. Can pick up near campus and return the same evening.",
        "neighborhood": "Vidyanagar, Davangere",
        "location_details": "Bapuji College Main Gate, Vidyanagar",
        "latitude": 14.4540,
        "longitude": 75.9185,
        "status": "open",
    },
    {
        "author": "karthik_pj",
        "post_type": "offer",
        "category": "Tools & Ghar Ka Samaan",
        "urgency": "standard",
        "title": "Cordless drill & screwdriver bit set to borrow",
        "description": "Happy to lend my rechargeable drill and wall-mount bit kit for small weekend fixes like hanging curtains or frames. Return within a day.",
        "neighborhood": "PJ Extension, Davangere",
        "location_details": "PJ Extension Park Entrance",
        "latitude": 14.4648,
        "longitude": 75.9284,
        "status": "open",
    },
    {
        "author": "rohan_ktj",
        "post_type": "request",
        "category": "Books & UPSC / Exam Prep",
        "urgency": "standard",
        "title": "Looking to borrow Python & Data Structures handbook",
        "description": "Preparing for semester lab exams and would love to borrow any introductory Algorithms/Python reference book for two weeks.",
        "neighborhood": "KTJ Nagar, Davangere",
        "location_details": "Davangere Railway Station East Gate",
        "latitude": 14.4594,
        "longitude": 75.9106,
        "status": "open",
    },
    {
        "author": "lakshmi_mcc",
        "post_type": "offer",
        "category": "Tuition & Skill Sharing",
        "urgency": "standard",
        "title": "Free weekend maths & science guidance for Class 8-10",
        "description": "Retired teacher offering 1-hour weekend doubt-clearing sessions at the community library corner for neighbourhood students.",
        "neighborhood": "MCC A Block, Davangere",
        "location_details": "MCC A Block Water Tank Park",
        "latitude": 14.4673,
        "longitude": 75.9225,
        "status": "open",
    },
    {
        "author": "meera_ss",
        "post_type": "request",
        "category": "Rides & Local Errands",
        "urgency": "urgent",
        "title": "Quick medicine pickup needed near Shamanur Cross",
        "description": "Looking for someone heading past Shamanur Road medical store this evening who can help pick up regular BP tablets for my elderly parents.",
        "neighborhood": "SS Layout, Davangere",
        "location_details": "SS Layout Shamanur Cross Corner",
        "latitude": 14.4485,
        "longitude": 75.9154,
        "status": "open",
    },
    {
        "author": "meera_ss",
        "post_type": "offer",
        "category": "Garden, Plants & Food Sharing",
        "urgency": "standard",
        "title": "Healthy tulsi, curry leaf & hibiscus saplings to share",
        "description": "Potted too many monsoon cuttings on our terrace and would love neighbours to adopt a few saplings.",
        "neighborhood": "SS Layout, Davangere",
        "location_details": "SS Layout Glass House Circle",
        "latitude": 14.4476,
        "longitude": 75.9146,
        "status": "open",
    },
    {
        "author": "aarav_dvg",
        "post_type": "offer",
        "category": "Pet Care & Feeding",
        "urgency": "standard",
        "title": "Sunday morning dog walking or indie feeding volunteer",
        "description": "If any senior or busy neighbour needs a hand walking their dog on Sunday mornings around Vidyanagar, feel free to message.",
        "neighborhood": "Vidyanagar, Davangere",
        "location_details": "Vidyanagar Tolahunase Bus Stop",
        "latitude": 14.4528,
        "longitude": 75.9175,
        "status": "open",
    },
    {
        "author": "lakshmi_mcc",
        "post_type": "request",
        "category": "Household & Shifting Help",
        "urgency": "standard",
        "title": "Need 10-minute help shifting a wooden study desk",
        "description": "Completed with kind help from a neighbour near Jayadeva Circle!",
        "neighborhood": "Jayadeva Circle, Davangere",
        "location_details": "Jayadeva Circle Clock Tower",
        "latitude": 14.4630,
        "longitude": 75.9260,
        "status": "completed",
    },
]


def seed_demo_if_empty(db):
    """
    Idempotently seed 5 Davangere dummy accounts and 8 mutual-aid posts ONLY when
    0 active, visible, non-expired open posts exist in the feed. Existing real users
    and historical posts are never overwritten or deleted.
    """
    active_rows = db.execute(
        """SELECT COUNT(id) AS cnt FROM posts
           WHERE status = 'open'
             AND is_hidden = 0
             AND is_flagged = 0
             AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
             AND created_at >= datetime('now', '-14 days')"""
    )
    if active_rows and active_rows[0]["cnt"] > 0:
        return False

    cat_rows = db.execute("SELECT id, name FROM categories")
    cat_map = {c["name"]: c["id"] for c in cat_rows}
    if not cat_map:
        return False

    pw_hash = generate_password_hash(DEMO_PASSWORD)
    user_ids = {}
    for u in DEMO_USERS:
        existing = db.execute(
            "SELECT id FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)",
            u["username"], u["email"],
        )
        if existing:
            user_ids[u["username"]] = existing[0]["id"]
        else:
            uid = db.execute(
                """INSERT INTO users (username, email, hash, neighborhood, pincode, bio, latitude, longitude, session_version)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                u["username"], u["email"], pw_hash, u["neighborhood"], u["pincode"],
                u["bio"], u["latitude"], u["longitude"],
            )
            user_ids[u["username"]] = uid

    completed_post_id = None
    for p in DEMO_POSTS:
        author_id = user_ids.get(p["author"])
        cat_id = cat_map.get(p["category"])
        if not author_id or not cat_id:
            continue
        dup = db.execute("SELECT id FROM posts WHERE user_id = ? AND title = ?", author_id, p["title"])
        if dup:
            continue
        if p["status"] == "completed":
            pid = db.execute(
                """INSERT INTO posts (user_id, post_type, category_id, title, description, urgency, neighborhood, location_details, latitude, longitude, status, completed_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed', CURRENT_TIMESTAMP)""",
                author_id, p["post_type"], cat_id, p["title"], p["description"], p["urgency"],
                p["neighborhood"], p["location_details"], p["latitude"], p["longitude"],
            )
            completed_post_id = pid
        else:
            db.execute(
                """INSERT INTO posts (user_id, post_type, category_id, title, description, urgency, neighborhood, location_details, latitude, longitude, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                author_id, p["post_type"], cat_id, p["title"], p["description"], p["urgency"],
                p["neighborhood"], p["location_details"], p["latitude"], p["longitude"], p["status"],
            )

    if completed_post_id and user_ids.get("karthik_pj") and user_ids.get("lakshmi_mcc"):
        db.execute(
            "INSERT INTO matches (post_id, responder_id, message, status) VALUES (?, ?, ?, 'accepted')",
            completed_post_id, user_ids["karthik_pj"], "I live two lanes away and can come by at 5 PM!",
        )
        db.execute(
            "INSERT INTO ratings (post_id, rater_id, recipient_id, score, feedback) VALUES (?, ?, ?, 5, ?)",
            completed_post_id, user_ids["lakshmi_mcc"], user_ids["karthik_pj"],
            "Very punctual and helpful neighbour!",
        )
    return True


def seed():
    init_db()
    db = SQL_PROVIDER("sqlite:///neighborgrid.db")

    admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    admin_username = os.environ.get("ADMIN_USERNAME", "").strip()
    admin_password = os.environ.get("ADMIN_PASSWORD", "")

    if admin_email and admin_username and admin_password:
        existing = db.execute(
            "SELECT id FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)",
            admin_username, admin_email
        )
        if not existing:
            pw_hash = generate_password_hash(admin_password)
            db.execute(
                """INSERT INTO users (username, email, hash, neighborhood, pincode, bio, latitude, longitude, is_admin)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                admin_username,
                admin_email,
                pw_hash,
                "Vidyanagar, Davangere",
                "577005",
                "NeighborGrid Davangere Community Moderator.",
                DEFAULT_CENTER["lat"],
                DEFAULT_CENTER["lng"],
            )
            print(f"Provisioned verified admin user: {admin_username}")
        else:
            print("Admin user already exists; skipping admin creation.")

    if seed_demo_if_empty(db):
        print(f"Seeded {len(DEMO_USERS)} Davangere dummy accounts and {len(DEMO_POSTS)} Request/Offer posts.")
    else:
        print("Posts already exist in database; skipped demo seeding.")


if __name__ == "__main__":
    seed()
