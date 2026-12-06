"""
Idempotent, non-destructive migration script to copy existing data
from local SQLite (neighborgrid.db) to PostgreSQL (DATABASE_URL).
Usage:
    DATABASE_URL=postgresql://... python migrate_sqlite_to_postgres.py
"""

import os
import sqlite3
from sqlalchemy import create_engine, text
from db_helper import normalize_database_url
from init_db import init_db


def migrate():
    pg_url = normalize_database_url(os.environ.get("DATABASE_URL", ""))
    if not pg_url:
        raise RuntimeError("DATABASE_URL environment variable must be set.")

    sqlite_path = os.environ.get("DATABASE_PATH", "neighborgrid.db")
    if not os.path.exists(sqlite_path):
        print(f"No SQLite file found at {sqlite_path}; nothing to migrate.")
        return

    init_db()

    s_conn = sqlite3.connect(sqlite_path)
    s_conn.row_factory = sqlite3.Row
    engine = create_engine(pg_url, pool_pre_ping=True)

    tables = ["users", "posts", "matches", "reports", "ratings", "messages"]
    with engine.begin() as pg:
        for table in tables:
            rows = [dict(r) for r in s_conn.execute(f"SELECT * FROM {table}").fetchall()]
            if not rows:
                continue
            cols = [c for c in rows[0].keys() if c != "email_verified"]
            col_list = ", ".join(cols)
            param_list = ", ".join(f":{c}" for c in cols)
            stmt = text(f"INSERT INTO {table} ({col_list}) VALUES ({param_list}) ON CONFLICT DO NOTHING")
            for row in rows:
                filtered = {c: row[c] for c in cols}
                pg.execute(stmt, filtered)
            # Sync Postgres sequence to max(id)
            pg.execute(text(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), COALESCE((SELECT MAX(id) FROM {table}), 1))"))
            print(f"Migrated {len(rows)} rows into {table}.")

    s_conn.close()
    print("SQLite -> PostgreSQL migration complete.")


if __name__ == "__main__":
    migrate()
