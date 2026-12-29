# AI Citation (CS50x Final Project): Dual SQLite/PostgreSQL adapter and dialect/timestamp
# normalization developed with assistance from Google Antigravity / Gemini.

import os
import re
import sqlite3
from datetime import date, datetime


def normalize_database_url(raw_url):
    """Normalize Render's postgres:// or postgresql:// URL for SQLAlchemy + psycopg."""
    if not raw_url:
        return None
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _translate_sql_for_postgres(sql):
    """Translate SQLite-specific idioms (datetime('now', ...), ? placeholders) to Postgres."""
    # datetime('now', '-14 days') -> (NOW() AT TIME ZONE 'UTC' - INTERVAL '14 days')
    sql = re.sub(
        r"datetime\(\s*'now'\s*,\s*'(-?\d+)\s+(seconds?|minutes?|hours?|days?)'\s*\)",
        lambda m: f"(NOW() AT TIME ZONE 'UTC' + INTERVAL '{m.group(1)} {m.group(2)}')",
        sql,
        flags=re.IGNORECASE,
    )
    sql = re.sub(
        r"datetime\(\s*'now'\s*\)",
        "(NOW() AT TIME ZONE 'UTC')",
        sql,
        flags=re.IGNORECASE,
    )
    return sql


class SQL:
    """
    Unified database wrapper supporting PostgreSQL (via DATABASE_URL + SQLAlchemy)
    and local SQLite (when DATABASE_URL is unset).
    """

    def __init__(self, url=None):
        env_db_url = os.environ.get("DATABASE_URL", "").strip()
        if env_db_url and (not url or "neighborgrid.db" in url):
            self.pg_url = normalize_database_url(env_db_url)
            self.backend = "postgres"
            from sqlalchemy import create_engine
            self.engine = create_engine(
                self.pg_url,
                pool_pre_ping=True,
                pool_recycle=300,
                pool_size=int(os.environ.get("DB_POOL_SIZE", "5")),
                max_overflow=int(os.environ.get("DB_MAX_OVERFLOW", "10")),
            )
            self.db_path = None
        else:
            self.backend = "sqlite"
            self.engine = None
            raw = url or os.environ.get("DATABASE_PATH", "neighborgrid.db")
            if raw.startswith("sqlite:///"):
                self.db_path = raw[len("sqlite:///"):]
            elif raw.startswith("sqlite://"):
                self.db_path = raw[len("sqlite://"):]
            else:
                self.db_path = raw

    def _get_sqlite_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def execute(self, sql, *args):
        params = args
        if len(args) == 1 and isinstance(args[0], (list, tuple)):
            params = args[0]

        sql_trimmed = sql.strip().upper()

        if self.backend == "postgres":
            from sqlalchemy import text
            pg_sql = _translate_sql_for_postgres(sql)
            # Replace ? placeholders with :p0, :p1, ...
            bind_params = {}
            idx = 0
            out_parts = []
            for ch in pg_sql:
                if ch == "?":
                    key = f"p{idx}"
                    out_parts.append(f":{key}")
                    bind_params[key] = params[idx]
                    idx += 1
                else:
                    out_parts.append(ch)
            pg_sql_bound = "".join(out_parts)

            if sql_trimmed.startswith("INSERT") and "RETURNING" not in sql_trimmed:
                pg_sql_bound = pg_sql_bound.rstrip().rstrip(";") + " RETURNING id"

            with self.engine.begin() as conn:
                result = conn.execute(text(pg_sql_bound), bind_params)
                if sql_trimmed.startswith("SELECT") or sql_trimmed.startswith("WITH") or "RETURNING" in pg_sql_bound.upper():
                    if sql_trimmed.startswith("INSERT"):
                        row = result.fetchone()
                        return row[0] if row else None
                    rows = []
                    for r in result.mappings().all():
                        d = dict(r)
                        for k, v in d.items():
                            if isinstance(v, datetime):
                                d[k] = v.strftime("%Y-%m-%d %H:%M:%S")
                            elif isinstance(v, date):
                                d[k] = v.isoformat()
                        rows.append(d)
                    return rows
                return result.rowcount

        # SQLite path
        conn = self._get_sqlite_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            if sql_trimmed.startswith("SELECT") or sql_trimmed.startswith("WITH") or "RETURNING" in sql_trimmed:
                rows = [dict(row) for row in cursor.fetchall()]
                conn.commit()
                return rows
            elif sql_trimmed.startswith("INSERT"):
                last_id = cursor.lastrowid
                conn.commit()
                return last_id
            else:
                row_count = cursor.rowcount
                conn.commit()
                return row_count
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()


SQL_PROVIDER = SQL
