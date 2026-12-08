"""
Idempotent database initialization and schema migration for NeighborGrid.
Supports both PostgreSQL (via DATABASE_URL) and local SQLite.
Never drops or resets existing user data.
"""

import os
import sqlite3
from db_helper import normalize_database_url

CATEGORIES = [
    ("Tools & Ghar Ka Samaan", "Borrow or lend drills, ladders, spanners, repair kits.", "fa-wrench"),
    ("Tuition & Skill Sharing", "Coding, maths, music, yoga, spoken English, cooking.", "fa-graduation-cap"),
    ("Rides & Local Errands", "Carpooling to metro/station, sabzi mandi, medicine pickup.", "fa-motorcycle"),
    ("Pet Care & Feeding", "Dog walking, feeding community indies, pet sitting.", "fa-paw"),
    ("Household & Shifting Help", "Help moving furniture, shifting flats, quick plumbing/electrical fixes.", "fa-hands-helping"),
    ("Emergency Aid & Blood Request", "Urgent medical assistance, O+/A+ blood donors, disaster relief.", "fa-heartbeat"),
    ("Books & UPSC / Exam Prep", "Share competitive exam guides, textbooks, novels, board games.", "fa-book-open"),
    ("Garden, Plants & Food Sharing", "Terrace garden cuttings, tulsi/curry leaves, surplus festive sweets/mithai.", "fa-seedling"),
]


def _init_postgres(raw_url):
    from sqlalchemy import create_engine, text
    engine = create_engine(normalize_database_url(raw_url), pool_pre_ping=True)

    ddl_statements = [
        """CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            hash TEXT NOT NULL,
            neighborhood TEXT NOT NULL,
            pincode TEXT,
            phone TEXT,
            bio TEXT,
            latitude DOUBLE PRECISION,
            longitude DOUBLE PRECISION,
            is_admin INTEGER NOT NULL DEFAULT 0,
            is_banned INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS categories (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            description TEXT,
            icon TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS posts (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            post_type TEXT NOT NULL CHECK(post_type IN ('request', 'offer')),
            category_id INTEGER NOT NULL REFERENCES categories(id),
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            urgency TEXT NOT NULL DEFAULT 'standard' CHECK(urgency IN ('standard', 'urgent')),
            neighborhood TEXT NOT NULL,
            location_details TEXT,
            latitude DOUBLE PRECISION,
            longitude DOUBLE PRECISION,
            status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'completed', 'cancelled')),
            is_hidden INTEGER NOT NULL DEFAULT 0,
            is_flagged INTEGER NOT NULL DEFAULT 0,
            expires_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS matches (
            id SERIAL PRIMARY KEY,
            post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            responder_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            message TEXT,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'declined')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(post_id, responder_id)
        )""",
        """CREATE TABLE IF NOT EXISTS reports (
            id SERIAL PRIMARY KEY,
            post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            reporter_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            reason TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(post_id, reporter_id)
        )""",
        """CREATE TABLE IF NOT EXISTS ratings (
            id SERIAL PRIMARY KEY,
            post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            rater_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            score INTEGER NOT NULL CHECK(score BETWEEN 1 AND 5),
            feedback TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(post_id, rater_id)
        )""",
        """CREATE TABLE IF NOT EXISTS messages (
            id SERIAL PRIMARY KEY,
            post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            receiver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            content TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            read_at TIMESTAMP,
            idempotency_key TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS admin_audit_logs (
            id SERIAL PRIMARY KEY,
            admin_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            action TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id INTEGER NOT NULL,
            reason TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        "CREATE INDEX IF NOT EXISTS idx_audit_admin ON admin_audit_logs(admin_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_posts_feed ON posts (neighborhood, status, is_hidden, urgency, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status)",
        "CREATE INDEX IF NOT EXISTS idx_posts_category ON posts(category_id)",
        "CREATE INDEX IF NOT EXISTS idx_posts_created ON posts(created_at)",
        "CREATE INDEX IF NOT EXISTS idx_posts_updated ON posts(updated_at)",
        "CREATE INDEX IF NOT EXISTS idx_posts_user ON posts(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_matches_post ON matches(post_id)",
        "CREATE INDEX IF NOT EXISTS idx_matches_responder ON matches(responder_id)",
        "CREATE INDEX IF NOT EXISTS idx_messages_post ON messages(post_id)",
        "CREATE INDEX IF NOT EXISTS idx_messages_thread ON messages(post_id, id)",
        "CREATE INDEX IF NOT EXISTS idx_messages_receiver ON messages(receiver_id, is_read)",
    ]

    with engine.begin() as conn:
        for stmt in ddl_statements:
            conn.execute(text(stmt))
        for name, desc, icon in CATEGORIES:
            conn.execute(
                text("INSERT INTO categories (name, description, icon) VALUES (:n, :d, :i) ON CONFLICT (name) DO NOTHING"),
                {"n": name, "d": desc, "i": icon},
            )


def init_db():
    env_db_url = os.environ.get("DATABASE_URL", "").strip()
    if env_db_url:
        _init_postgres(env_db_url)
        return

    db_path = os.environ.get("DATABASE_PATH", "neighborgrid.db")
    conn = sqlite3.connect(db_path)
    with open("schema.sql", "r", encoding="utf-8") as f:
        conn.executescript(f.read())

    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(posts);")
    columns = [col[1] for col in cursor.fetchall()]
    if "is_flagged" not in columns:
        cursor.execute("ALTER TABLE posts ADD COLUMN is_flagged INTEGER NOT NULL DEFAULT 0;")
    if "updated_at" not in columns:
        cursor.execute("ALTER TABLE posts ADD COLUMN updated_at TIMESTAMP;")
        cursor.execute("UPDATE posts SET updated_at = created_at WHERE updated_at IS NULL;")

    cursor.execute("PRAGMA table_info(users);")
    u_columns = [col[1] for col in cursor.fetchall()]
    if "is_banned" not in u_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN is_banned INTEGER NOT NULL DEFAULT 0;")

    cursor.execute("PRAGMA table_info(messages);")
    m_columns = [col[1] for col in cursor.fetchall()]
    if "idempotency_key" not in m_columns:
        cursor.execute("ALTER TABLE messages ADD COLUMN idempotency_key TEXT;")
    if "read_at" not in m_columns:
        cursor.execute("ALTER TABLE messages ADD COLUMN read_at TIMESTAMP;")

    cursor.execute("DROP TABLE IF EXISTS email_otps;")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_posts_category ON posts(category_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_posts_created ON posts(created_at);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_posts_updated ON posts(updated_at);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_posts_user ON posts(user_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_matches_post ON matches(post_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_matches_responder ON matches(responder_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_messages_post ON messages(post_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_messages_thread ON messages(post_id, id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_messages_receiver ON messages(receiver_id, is_read);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_admin ON admin_audit_logs(admin_id, created_at);")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Database schema migration completed successfully.")
