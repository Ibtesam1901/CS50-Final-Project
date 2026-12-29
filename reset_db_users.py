"""
One-time administrative CLI utility to delete all existing user accounts, posts,
matches, messages, ratings, reports, recovery codes, bans, and logs while
preserving schema and the 8 standard categories.

Supports both PostgreSQL (via DATABASE_URL in Render Shell) and local SQLite.
Never imported or run automatically by app.py.

Usage:
    python reset_db_users.py --yes               # Wipe all user data (0 users)
    python reset_db_users.py --yes --with-demo   # Wipe old users, then seed fresh Davangere demo posts

AI Citation (CS50x Final Project): Administrative database cleanup CLI assisted by Google Antigravity / Gemini.
"""

import argparse
from init_db import init_db
from db_helper import SQL_PROVIDER


TABLES_TO_CLEAR = [
    "admin_audit_logs",
    "security_logs",
    "ip_rate_limits",
    "banned_identifiers",
    "recovery_codes",
    "messages",
    "ratings",
    "reports",
    "matches",
    "posts",
    "users",
]


def reset_all_user_data(with_demo=False):
    init_db()
    db = SQL_PROVIDER("sqlite:///neighborgrid.db")

    for tbl in TABLES_TO_CLEAR:
        db.execute(f"DELETE FROM {tbl}")

    if db.backend == "postgres":
        for tbl in TABLES_TO_CLEAR:
            db.execute(f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), 1, false)")
    else:
        for tbl in TABLES_TO_CLEAR:
            try:
                db.execute("DELETE FROM sqlite_sequence WHERE name = ?", tbl)
            except Exception:
                pass

    if with_demo:
        from seed import seed_demo_if_empty
        seed_demo_if_empty(db)
        print("Cleared all previous user data and seeded fresh Davangere demo accounts/posts.")
    else:
        print("Cleared all previous user accounts, logins, posts, messages, and logs (0 users).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Delete all previous user data safely.")
    parser.add_argument("--yes", action="store_true", help="Confirm deleting all user accounts and posts.")
    parser.add_argument("--with-demo", action="store_true", help="Re-seed fresh Davangere dummy posts after wiping.")
    args = parser.parse_args()

    if not args.yes:
        raise SystemExit("Aborted: pass --yes to confirm deleting all user data.")
    reset_all_user_data(with_demo=args.with_demo)
