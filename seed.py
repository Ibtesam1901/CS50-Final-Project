"""
Production-safe seed script for NeighborGrid (Davangere, Karnataka).
Ensures schema and the 8 standard mutual-aid categories exist, and optionally
provisions one verified admin user if ADMIN_EMAIL, ADMIN_USERNAME, and ADMIN_PASSWORD
environment variables are set. Never creates dummy users or posts.

AI Citation (CS50x Final Project): Production-safe admin seeder updated with assistance from Google Antigravity / Gemini.
"""

import os
from werkzeug.security import generate_password_hash
from init_db import init_db
from db_helper import SQL_PROVIDER
from config import DEFAULT_CENTER

# Ensure database tables, indexes, and 8 categories exist
init_db()

db = SQL_PROVIDER("sqlite:///neighborgrid.db")


def seed():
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
            print("Admin user already exists; skipping.")
    else:
        print("ADMIN_* env vars not set; initialized categories only (empty database).")


if __name__ == "__main__":
    seed()
