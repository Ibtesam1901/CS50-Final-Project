# NeighborGrid · Mohalla Feed (CS50x Final Project)
#### Video Demo: <TODO: Paste your YouTube URL here before running submit50>
#### Live Deployment: https://neighbor-grid.onrender.com/
#### Description:

**NeighborGrid** is a hyperlocal, strictly **non-monetary** mutual-aid web application built for residential neighbourhoods (*mohallas*) in **Davangere, Karnataka**, developed as my final project for Harvard University's **CS50x: Introduction to Computer Science**.

In urban Indian neighbourhoods, residents live physically close yet often lack a trusted, spam-free way to borrow a step ladder for an hour, offer coding or exam prep help, pick up medicine for a senior neighbour, or share extra garden cuttings. Commercial classifieds flood feeds with pricing and ads, while sharing personal phone numbers or exact home addresses in large public chat groups creates privacy risks. NeighborGrid solves both problems by pairing strict non-commercial content filtering with privacy-first geolocation and moderated 1-to-1 matching—without money, ads, or middlemen.

---

## 1. Key Features

### A. Strict Non-Commercial Mutual Aid (`helpers.py`)
- Server-side regex enforcement (`check_commercial_content`) inspects post titles, descriptions, and location notes on creation and editing.
- Automatically blocks currency symbols (`₹`, `Rs`, `INR`, `/-`), English selling/rental terms (`for sale`, `price`, `COD`, `charge`), digital payment wallets (`UPI`, `GPay`, `PhonePe`, `Paytm`), and Hindi/Hinglish commercial terms (`bechna`, `kimat`, `daam`, `rupaye`).

### B. Privacy Shielding & Davangere Geofencing (`config.py`, `helpers.py`)
- **Username-Only Identity:** Other residents only ever see your `username`, general Davangere locality, and mutual-aid reputation/ratings (`profile.html`). Email addresses and phone numbers are never rendered publicly (`Only your username is visible to other neighbours`).
- **~100m Coordinate Jitter:** `jitter_coordinate()` rounds coordinates to 3 decimal places (~110m) before public map or feed API rendering so exact house locations remain private.
- **Public Meeting Point Guard:** `check_private_address()` detects accidental flat/door/house numbers (e.g., `Flat 402`, `House No. 12`, `Door No. 5`) and warns users to select public Davangere landmarks instead.
- **Service-Area Fencing:** All coordinates are validated against the Davangere bounding box (`14.35–14.58°N, 75.82–76.02°E`) across 10 standardized localities (Vidyanagar, MCC A & B Block, PJ Extension, SS Layout, KTJ Nagar, Jayadeva Circle, Anjaneya Badavane, Nittuvalli, Shamanur Road).

### C. Post Lifecycle, Distance Sorting & Live Updates
- **Mutual-Aid Lifecycle:** Every post transitions strictly through `open → in_progress → completed` (unlocking mutual 1–5 star ratings) or `cancelled`.
- **Interactive Leaflet Map (`/map` & `/feed`):** Centered on Davangere (`14.4644, 75.9218`), displaying jittered pins with category/urgency filtering, Haversine distance (`haversine_km`), and OpenStreetMap tile-error fallbacks.
- **Page-Visibility Short Polling (`main.js`, `post_detail.js`):** Feed updates poll `/api/posts/updates` every 10s, notification badges poll `/api/notifications/summary` every 18s, and unlocked 1-to-1 private chats poll `/api/threads/<id>/messages` every 3s (throttling to 15s when backgrounded) with `idempotency_key` duplicate prevention and client-side UTC-to-local time rendering.
- **Repost Anti-Abuse (`POST /post/<id>/repost`):** Enforces ownership (`403`), `open` + visible state (`409`), a 24-hour cooldown, a cap of 3 reposts per post, and a `5 per hour` rate limit.

### D. Account Security, Recovery Codes & Profile Management
- **Authentication & Recovery Without Email:** Passwords use Werkzeug `scrypt` hashing (`8+` chars with letter and digit). Because free-tier email OTP delivery proved unreliable in early testing, registration (`POST /register`) immediately issues **8 single-use `XXXXX-XXXXX` recovery codes** (hashed with `pbkdf2:sha256:100000`), displayed once on `/recovery-codes` with Copy and `.txt` download buttons, and usable on `/forgot-password` to reset passwords and revoke old sessions via `session_version`.
- **Brute-Force & Ban Resistance:** Failed logins trigger a 15-minute database lockout after 5 consecutive failures (`failed_login_count`, `locked_until`), persisted alongside `ip_rate_limits`, `Flask-Limiter`, and a styled `429` page. When an admin bans an account, normalized email and phone numbers are stored as keyed HMAC-SHA256 digests in `banned_identifiers` to block trivial re-registration.
- **Profile & Security Settings (`/profile/edit`):** Residents can update their locality, change usernames (with a 30-day cooldown), update email/phone (requiring current password), rotate passwords (revoking other sessions), regenerate recovery codes, and inspect their personal `security_logs`.
- **OWASP Headers & Strict CSP:** Zero `'unsafe-inline'` in `script-src` (using per-request `csp_nonce` and external `static/js/*.js` modules), `POST`-only CSRF-verified `/logout`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and HSTS in HTTPS production.

---

## 2. Design Choices & Trade-Offs Debated

1. **Short Polling vs. WebSockets:** WebSockets require dedicated worker classes (`eventlet`/`gevent`) or external pub/sub brokers that add fragility on free cloud tiers. Page-Visibility-aware short polling (`main.js`, `post_detail.js`) works reliably on standard WSGI threads while throttling automatically when tabs are inactive.
2. **Recovery Codes vs. Email/OTP Verification:** Early versions used the Resend email API for 6-digit OTP verification, which blocked legitimate signups when unverified sender domains encountered delivery failures. Removing OTP and replacing account recovery with 8 single-use hashed recovery codes (plus an admin temporary-password fallback with `must_change_password=1`) kept registration reliable offline and in production.
3. **Dual SQLite / PostgreSQL Abstraction (`db_helper.py`) vs. Ephemeral Disk:** Storing `neighborgrid.db` on Render's ephemeral disk caused user data to reset on deploys. Rather than rewriting every query into ORM models, `db_helper.SQL` translates `?` placeholders and SQLite `datetime('now')` expressions dynamically to PostgreSQL (`SQLAlchemy` + `psycopg`), resynchronizes PostgreSQL `SERIAL` sequences on startup (`init_db.py`), and normalizes returned `datetime` objects into ISO strings while keeping local SQLite zero-config for development and `pytest`.
4. **Single Gunicorn Worker (`--workers 1 --threads 4`) vs. Multiple Workers:** Multi-worker Gunicorn splits `Flask-Limiter`'s default `memory://` counters across processes. Running 1 process with 4 threads (`Procfile`) shares limiter state cleanly while supporting optional `REDIS_URL` / `RATELIMIT_STORAGE_URI` upgrades.
5. **Custom Warm Editorial Design System (`theme.css`) without Build Steps:** Using CSS custom properties (`#A1B5A8`, `#CBB093`, `#DFA477`, `#A4624D`, `#F5DFC5`) over CDN Bootstrap 5 avoids Node/Webpack build complexity while guaranteeing zero pure white/black, `16px` mobile inputs, `>= 44x44px` tap targets, and strict CSP compliance.

---

## 3. Project File Structure

```text
CS50-Final-Project/
├── app.py                         # Core Flask application: security headers, CSRF, auth, feed, map, matching, chat, profile & admin routes
├── config.py                      # Single source of truth for Davangere DEFAULT_CENTER, SERVICE_BOUNDS, and 10 localities
├── db_helper.py                   # Dual-dialect SQL wrapper (PostgreSQL via SQLAlchemy+psycopg / local SQLite fallback) & dialect translator
├── extensions.py                  # Shared db factory preventing circular imports across blueprints
├── helpers.py                     # Commercial & residential address regex filters, ~100m jitter, safe redirects, HMAC normalization, recovery codes
├── init_db.py                     # Idempotent schema creation, column migrations, indexes, ban backfill, and Postgres SERIAL sequence sync
├── logging_config.py              # Single-line JSON structured logging, X-Request-ID tracking, and optional Sentry error scrubbing
├── migrate_sqlite_to_postgres.py  # Non-destructive CLI script to copy existing SQLite data into PostgreSQL
├── schema.sql                     # Reference DDL schema (12 tables + indexes + 8 categories)
├── seed.py                        # Production-safe category & optional environment-variable admin initializer
├── Procfile                       # Render Gunicorn startup command (--workers 1 --threads 4 --timeout 60)
├── pyproject.toml                 # pytest pythonpath and ruff linter configuration
├── requirements.txt               # Python package dependencies
├── .env.example                   # Sample environment variables template
├── DEPLOY.md                      # Detailed Render PostgreSQL and environment variable deployment guide
├── .github/workflows/ci.yml       # GitHub Actions CI running ruff lint and pytest against both SQLite and PostgreSQL 16
├── blueprints/
│   ├── __init__.py                # Blueprints package marker
│   └── health.py                  # Liveness (/health) and DB-latency readiness (/healthz) endpoints
├── docs/
│   ├── TECHNICAL_DOCUMENTATION.md # Full engineering handbook (architecture, ER diagram, data dictionary, security matrix)
│   ├── TECHNICAL_DOCUMENTATION.docx # Exported Word document copy
│   ├── AI_VIDEO_CONTENT_PACK.md   # Launch video scripts and social kit for Davangere outreach
│   └── diagrams/*.mmd             # 16 standalone Mermaid architecture and workflow diagrams
├── static/
│   ├── css/theme.css              # Strict 5-color tokenized stylesheet and Bootstrap/Leaflet overrides
│   ├── og-image.png               # 1200x630 Open Graph / Twitter social preview banner
│   └── js/                        # CSP-safe external scripts (main.js, feed.js, map_page.js, post_detail.js, post_form.js, profile_edit.js, recovery_codes.js)
├── templates/                     # 22 Jinja2 HTML templates (landing, feed, map, post detail/chat, auth, recovery codes, profile edit, admin, 403/404/429/500)
├── test_constraints.py            # SQLite schema check-constraint & unique-constraint verification test
├── test_suite.py                  # Early integration test script kept for reference
└── tests/
    └── test_neighborgrid.py       # 31 automated pytest unit/integration/security tests (32 total with test_constraints.py)
```

---

## 4. Local Setup & Running Tests

```bash
git clone https://github.com/Ibtesam1901/CS50-Final-Project.git
cd CS50-Final-Project
python -m venv venv
# Windows PowerShell: venv\Scripts\Activate.ps1
# macOS / Linux:      source venv/bin/activate
pip install -r requirements.txt
python init_db.py
python app.py
```

Run the automated test suite (`pytest` runs 32 tests covering content filters, bounds, registration, lockouts, recovery codes, banned identifiers, CSRF logout, strict CSP, repost rules, chat authorization, and health probes):

```bash
pytest -v
```

*(See [DEPLOY.md](DEPLOY.md) for Render PostgreSQL setup using `DATABASE_URL`, `SECRET_KEY`, and `/healthz`.)*

---

## 5. Technical Documentation & Diagrams

For the full engineering handbook covering system architecture, ER diagrams, all 43 routes, security controls, and the chronological decision log:
- **Engineering Handbook:** [docs/TECHNICAL_DOCUMENTATION.md](docs/TECHNICAL_DOCUMENTATION.md)
- **Mermaid Diagrams:** [docs/diagrams/](docs/diagrams/)

---

## 6. Academic Honesty & AI Tools Citation

Built by **Syed Hassan Ibtesam** for Harvard University's **CS50x**.
- **AI Assistance Citation:** In accordance with CS50x's Final Project Academic Honesty policy, AI coding assistants (**Google Antigravity / Gemini**) were used alongside my own design, product decisions, and review to assist with refactoring, dual SQLite/PostgreSQL query translation, OWASP security hardening, responsive CSS/UI styling, documentation generation, and expanding the `pytest` suite. Every usage is cited in code file headers across the repository.
- **Open-Source Libraries & Services:** Maps powered by [Leaflet.js](https://leafletjs.com/) and [OpenStreetMap](https://www.openstreetmap.org/), UI structure via [Bootstrap 5](https://getbootstrap.com/), icons by [Font Awesome](https://fontawesome.com/), and typography via [Google Fonts](https://fonts.google.com/) (*Fraunces* & *DM Sans*).
