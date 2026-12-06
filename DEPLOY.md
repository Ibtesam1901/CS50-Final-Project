# NeighborGrid Deployment Guide (Render + PostgreSQL)

## 1. Required Environment Variables
Set these in **Render Dashboard -> Environment**:
- `DATABASE_URL`: PostgreSQL connection string from your Render Managed Postgres (or external Postgres). `postgres://` is automatically normalized to `postgresql+psycopg://`.
- `SECRET_KEY`: Long random hex string (`python -c "import secrets; print(secrets.token_hex(32))"`). **Required in production**; the app refuses to boot without it.
- `FLASK_ENV`: `production`
- `ADMIN_EMAIL`, `ADMIN_USERNAME`, `ADMIN_PASSWORD` *(optional)*: Used by `seed.py` to provision an initial admin account if it does not already exist.

## 2. Render Service Settings
- **Build Command**: `pip install -r requirements.txt && python init_db.py`
- **Start Command**: `gunicorn --workers 2 --threads 4 --timeout 60 --graceful-timeout 30 --bind 0.0.0.0:$PORT app:app`
- **Health Check Path**: `/healthz` (verifies database connectivity so Render keeps the old version serving until the new one is healthy)

## 3. Migrating Existing SQLite Data to PostgreSQL
If you have existing data in `neighborgrid.db`:
```bash
DATABASE_URL="postgresql://..." python migrate_sqlite_to_postgres.py
```
The script is idempotent (`ON CONFLICT DO NOTHING`) and non-destructive.

## 4. Pre-Deploy Checklist
1. `pytest -v` passes locally.
2. `DATABASE_URL` and `SECRET_KEY` are set on Render.
3. Health check path is set to `/healthz`.
4. `init_db.py` runs safely without dropping tables.
