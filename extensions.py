"""
Shared application extensions for NeighborGrid.

AI Citation (CS50x Final Project): Blueprint-safe database extension scaffolded with Google Antigravity / Gemini.
"""

import os
from db_helper import SQL_PROVIDER


def create_db():
    """Initialize the SQL wrapper (PostgreSQL via DATABASE_URL or local SQLite)."""
    db_url = os.environ.get("DATABASE_PATH", "neighborgrid.db")
    if not db_url.startswith("sqlite:///"):
        db_url = f"sqlite:///{db_url}"
    return SQL_PROVIDER(db_url)


db = create_db()
