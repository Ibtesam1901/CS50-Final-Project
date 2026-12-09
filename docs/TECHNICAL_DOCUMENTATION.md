# NeighborGrid — Technical Architecture & Engineering Handbook

**Last verified against commit:** `63bf21c` (`2026-12-09`)  
**Project Name:** NeighborGrid (*Mohalla Feed — Davangere Edition*)  
**Document Version:** `2.1.0`  
**Repository:** `https://github.com/Ibtesam1901/CS50-Final-Project`  
**Live URL (from README):** `https://neighbor-grid.onrender.com/` *(Runtime availability/config external to git — NOT CONFIRMED IN CODE)*  
**Author:** Syed Hassan Ibtesam (CS50x Final Project)  
**Audience:** CS50x evaluators, incoming maintainers, security reviewers, DevOps operators, and community stakeholders.

---

## Table of Contents

1. [Cover & Document Control](#1-cover--document-control)
2. [Executive Summary](#2-executive-summary)
3. [Project Overview](#3-project-overview)
4. [Technology Stack & Justification](#4-technology-stack--justification)
5. [System Architecture](#5-system-architecture)
6. [Project Structure](#6-project-structure)
7. [Database Design](#7-database-design)
8. [Feature-by-Feature Documentation](#8-feature-by-feature-documentation)
9. [Complete Route Reference](#9-complete-route-reference)
10. [Security Architecture](#10-security-architecture)
11. [Frontend & UI/UX Design System](#11-frontend--uiux-design-system)
12. [Key Workflows with Diagrams](#12-key-workflows-with-diagrams)
13. [Configuration & Environment](#13-configuration--environment)
14. [Testing & Quality](#14-testing--quality)
15. [Project History & Decision Log](#15-project-history--decision-log)
16. [Challenges, Trade-offs & Lessons Learned](#16-challenges-trade-offs--lessons-learned)
17. [Limitations & Future Roadmap](#17-limitations--future-roadmap)
18. [Appendices (A–F)](#18-appendices)

---

## 1. Cover & Document Control

| Control Field | Verified Detail |
| :--- | :--- |
| **System Name** | NeighborGrid (Hyperlocal Mutual-Aid Web Platform for Davangere, Karnataka) |
| **Verified Commit Hash** | `63bf21c` (`2026-12-09`) |
| **Runtime Platform** | Python 3.12+/3.13, Flask `>=3.0.0`, Gunicorn `>=21.2.0`, Render Web Service |
| **Database Backends** | PostgreSQL (production via `DATABASE_URL`, SQLAlchemy + `psycopg[binary]`) and SQLite (local/testing fallback) |
| **Mapping & GIS** | Leaflet `1.9.4`, OpenStreetMap raster tiles (`tile.openstreetmap.org`), Nominatim API |
| **CI Pipeline** | `.github/workflows/ci.yml` (`ruff` lint + 32 `pytest` tests on SQLite and PostgreSQL 16) |

---

## 2. Executive Summary

### The Problem
Urban residential neighbourhoods (*mohallas*) and apartment societies have abundant idle resources—step ladders, cordless drills, exam textbooks, spare garden cuttings, bicycles, and practical skills—yet neighbours rarely know who nearby can help. Existing classifieds and hyperlocal marketplaces monetize interactions, flood feeds with commercial ads, and encourage sharing personal phone numbers or home addresses publicly.

### The Solution
**NeighborGrid** is a free, strictly non-commercial mutual-aid web application tailored for **Davangere, Karnataka**. Residents post **Requests** (e.g., borrowing a ladder for two hours) or **Offers** (e.g., tutoring Python or sharing terrace plants). Automated server-side filters block pricing, currency, and payment keywords (`₹`, `Rs`, `UPI`, `for sale`) as well as accidental residential door/flat addresses (`check_private_address`), while public maps obscure exact home locations with ~100m coordinate jitter (`jitter_coordinate`).

Only a user's **username** and general locality are ever visible to other neighbours. Private 1-to-1 chat unlocks strictly between the post owner and the accepted helper after an offer is accepted, transitioning posts cleanly through `open → in_progress → completed` (with mutual 1–5 star ratings) or `cancelled`.

---

## 3. Project Overview

### 3.1 Vision, Goals & Non-Goals
- **Vision:** Make non-monetary neighbourly help in Davangere safe, fast, and privacy-respecting.
- **Goals (Verified in Code):**
  1. Zero-friction registration without outbound email/OTP delivery failures (`888bb3f`), paired with 8 single-use offline recovery codes (`234577a`) and fast mobile submission (`9823c45`).
  2. Strict non-commercial mutual aid enforced server-side (`helpers.check_commercial_content`).
  3. Strict PII & location privacy (`username`-only public identity, ~100m map jitter, residential address warnings).
  4. Persistent zero-data-loss production deployment (`db_helper.py` PostgreSQL adapter, idempotent `init_db.py`, `SERIAL` sequence auto-sync).
- **Non-Goals:**
  1. Monetary transactions, classified ads, rentals, or UPI/payment integrations.
  2. Emergency medical/police/fire dispatch (every footer, post form, and `/guidelines` directs users to dial **112 / 100 / 108**).
  3. End-to-end encrypted (E2EE) messaging (chat is access-controlled `403` on the server and transported over HTTPS).

### 3.2 User Roles & Capabilities

| Role | Authentication State | Capabilities | Enforced Boundaries |
| :--- | :--- | :--- | :--- |
| **Visitor** | Unauthenticated (`session["user_id"]` unset) | View `/` (`landing.html`), `/feed`, `/map`, `/guidelines`, `/post/<id>`, `/profile/<username>`, `/health`, `/healthz`; submit `/api/user/location`; access `/login`, `/register`, `/forgot-password`. | `@login_required` redirects protected routes to `/login?next=<path>`; cannot view chat threads (`403`/redirect), submit posts, respond, rate, or edit profiles. |
| **Registered User** | Authenticated (`is_banned=0`) | `/` renders live feed; create/edit/repost/complete/cancel/delete own posts; respond to posts; accept/decline responses on own posts; message matched partner (`can_chat`); rate completed matches; report posts; manage `/dashboard`, `/profile/edit`, `/profile/password`, `/profile/recovery-codes`. | `403` on other users' posts/edits/matches/chats; `30`-day cooldown on username changes; `must_change_password=1` forces password change before browsing. |
| **Admin Moderator** | Authenticated + `is_admin=1` | All user powers plus `/admin/reports`, dismiss reports, hide/unhide/delete posts, ban/unban users, and reset user passwords with temporary credentials. | `@admin_required` returns `403` (`apology.html`) to non-admins; every action logged to `admin_audit_logs`. |
| **Banned User** | `is_banned=1` | None. | Blocked at `/login` (`403`); existing sessions cleared immediately in `before_request`; email/phone HMAC hashes stored in `banned_identifiers` block re-registration; posts hidden (`is_hidden=1`). |

### 3.3 CS50x Scope vs. Post-Submission Production Hardening
- **Initial CS50x MVP (`dc58fba`–`c73515e`):** Auth, SQLite CRUD, feed, matching, chat, ratings, Leaflet map, moderation, live polling.
- **Post-MVP Production Hardening (`6262a1a`–`63bf21c`):** Davangere geofencing, Resend email OTP (added then removed due to free-tier delivery failures), PostgreSQL persistence, `/healthz`, strict 5-color redesign, public landing page, structured JSON logging, CI workflow (SQLite + Postgres 16), strict non-inline CSP, account lockouts, recovery codes, banned-identifier HMAC hashing, `/profile/edit`, and Postgres `SERIAL` sequence synchronization.

### 3.4 Glossary
- **Mohalla:** Neighbourhood / residential colony.
- **Privacy Jitter:** Rounding latitude/longitude to 3 decimal places (`round(float(coord), 3)`, ~110m resolution) in `helpers.jitter_coordinate()` before exposing coordinates to feeds/maps.
- **Match:** Row in `matches` representing a neighbour's `pending`, `accepted`, or `declined` offer on a post.
- **Session Version:** Integer column (`users.session_version`) stored in the signed Flask cookie at login and validated on every request to revoke prior sessions on password reset, password change, or ban.
- **CSP Nonce:** Random per-request URL-safe token (`g.csp_nonce = secrets.token_urlsafe(16)`) emitted in `Content-Security-Policy` `script-src 'nonce-...'`.

---

## 4. Technology Stack & Justification

| Technology | Version (`requirements.txt` / CDN) | Why Chosen (Problem Solved) | Where Used in Codebase |
| :--- | :--- | :--- | :--- |
| **Python** | 3.12+ (CI) / 3.13 (local) | Rapid full-stack iteration, strong stdlib (`hmac`, `hashlib`, `secrets`, `re`, `math`). | `app.py`, `helpers.py`, `db_helper.py`, `init_db.py`, `config.py`, `logging_config.py`. |
| **Flask** | `>=3.0.0` | Explicit routing, lightweight WSGI integration, Blueprints, minimal abstraction overhead. | `app.py`, `blueprints/health.py`, `extensions.py`. |
| **Jinja2** | Bundled with Flask | Server-side rendering with automatic HTML context escaping against XSS. | `templates/*.html`, `templates/partials/logo.html`. |
| **Werkzeug** | `>=3.0.0` | `scrypt` password hashing and `pbkdf2:sha256:100000` recovery-code hashing + `check_password_hash`. | `app.py`, `seed.py`, `tests/test_neighborgrid.py`. |
| **SQLAlchemy** | `>=2.0.0` | Pooled PostgreSQL execution (`pool_pre_ping=True`, `pool_recycle=300`) and parameterized `:pN` binding. | `db_helper.py`, `init_db.py`, `migrate_sqlite_to_postgres.py`. |
| **psycopg[binary]** | `>=3.1.0` | PostgreSQL DBAPI driver compatible with Render Managed Postgres URLs (`postgresql+psycopg://`). | `db_helper.py`, `init_db.py`. |
| **SQLite** | Stdlib `sqlite3` | Zero-configuration local database for offline development and isolated `pytest` runs. | `db_helper.py`, `init_db.py`, `schema.sql`, `test_constraints.py`. |
| **cs50** | `>=9.3.0` | Listed in `requirements.txt` from initial CS50x scaffold; runtime DB layer uses custom `db_helper.SQL` directly. | `requirements.txt` (not imported by `app.py` or `db_helper.py`). |
| **Flask-Limiter** | `>=3.5.0` | Decorator-based rate limiting (`@limiter.limit`) supporting Redis or `memory://` fallback (`DummyLimiter` if absent). | `app.py`. |
| **Gunicorn** | `>=21.2.0` | Production WSGI server running 1 process with 4 threads (`Procfile`). | `Procfile`. |
| **Bootstrap 5 & Font Awesome** | `5.3.3` / `6.5.1` (CDN) | Responsive grid, modals, forms, and iconography customized via CSS variables. | `templates/layout.html`, `static/css/theme.css`. |
| **Leaflet.js & OSM** | `1.9.4` (`unpkg.com`) | Interactive maps without API billing keys or proprietary lock-in. | `templates/layout.html`, `static/js/feed.js`, `map_page.js`, `post_detail.js`. |
| **pytest** | `>=8.0.0` | Automated regression suite covering 32 tests across SQLite (local/CI) and Postgres 16 (CI). | `tests/test_neighborgrid.py`, `test_constraints.py`, `pyproject.toml`. |

---

## 5. System Architecture

### 5.1 High-Level System Architecture
**Title:** High-Level System Topology  
**Caption:** End-to-end runtime topology showing browser clients, CDNs/OSM, Render TLS ingress, Gunicorn, Flask, and dual SQLite/PostgreSQL storage.

```mermaid
flowchart TD
    Browser["Client Browser (HTML5, Bootstrap 5, Leaflet, JS)"]
    CDNs["External CDNs (Bootstrap, Font Awesome, Leaflet, Google Fonts)"]
    OSM["OpenStreetMap Tiles & Nominatim API"]
    Render["Render Web Service (HTTPS / TLS Termination)"]
    Gunicorn["Gunicorn WSGI (--workers 1 --threads 4)"]
    FlaskApp["Flask App (app.py + blueprints/health.py)"]
    DAL["Dual-Dialect Data Layer (db_helper.py + extensions.py)"]
    SQLite["SQLite (neighborgrid.db - Local Dev / Pytest)"]
    Postgres["PostgreSQL (DATABASE_URL - Render Production)"]
    Sentry["Sentry Error Tracking (Optional SENTRY_DSN)"]
    Redis["Redis Rate-Limit Store (Optional REDIS_URL)"]

    Browser <-->|"HTTPS SSR + JSON APIs"| Render
    Browser -.->|"Static CSS/JS/Fonts"| CDNs
    Browser -.->|"Map Tiles & Geocoding"| OSM
    Render --> Gunicorn
    Gunicorn --> FlaskApp
    FlaskApp --> DAL
    DAL -->|"DATABASE_URL unset"| SQLite
    DAL -->|"DATABASE_URL set"| Postgres
    FlaskApp -.->|"Exceptions (if SENTRY_DSN)"| Sentry
    FlaskApp -.->|"Rate-limit counters"| Redis
```

*Explanation:* Clients interact exclusively over HTTPS with Render, which terminates TLS and forwards traffic to a single multi-threaded Gunicorn worker (`--workers 1 --threads 4`). Flask renders Jinja2 templates or JSON payloads while loading vendor CSS/JS and OpenStreetMap tiles from CSP-allowlisted CDNs. `db_helper.py` inspects `DATABASE_URL` at startup to select PostgreSQL (with SQLAlchemy connection pooling) or local SQLite.

### 5.2 Layered Component Architecture
**Title:** Modular Application Layers  
**Caption:** Separation of templates/assets, Flask routes/observability, domain filters/config, and database access.

```mermaid
flowchart TB
    subgraph Presentation ["Presentation Layer"]
        Templates["Jinja2 Templates (templates/*.html + partials/logo.html)"]
        CSS["Design System (static/css/theme.css)"]
        JS["Client Scripts (static/js/*.js)"]
    end

    subgraph Application ["Application & Routing Layer"]
        Routes["Flask Routes (app.py)"]
        HealthBP["Health Blueprint (blueprints/health.py)"]
        Obs["Observability (logging_config.py)"]
    end

    subgraph Domain ["Domain & Security Layer"]
        Helpers["Validators, Filters, HMAC, Recovery Codes (helpers.py)"]
        Config["Davangere Bounds, Localities & Center (config.py)"]
    end

    subgraph Persistence ["Data Access & Schema Layer"]
        Ext["Shared DB Extension (extensions.py)"]
        DBH["SQL Wrapper & Dialect Translator (db_helper.py)"]
        InitDB["Idempotent Migrations (init_db.py + schema.sql)"]
    end

    Templates --> Routes
    CSS --> Templates
    JS --> Templates
    Routes --> Helpers
    Routes --> Config
    Routes --> Obs
    Routes --> Ext
    HealthBP --> Ext
    Ext --> DBH
    InitDB --> DBH
```

*Explanation:* Presentation templates carry zero inline `<script>` logic and zero `on*=` attributes; page-specific JS modules under `static/js/` consume JSON configuration blocks (`<script type="application/json">`). `extensions.py` instantiates `db` cleanly for both `app.py` and `blueprints/health.py`. Domain checks (commercial language filter, private address detection, HMAC identifier hashing, and Davangere service bounds) live in `helpers.py` and `config.py`.

### 5.3 Request Lifecycle
**Title:** HTTP Request Lifecycle  
**Caption:** Hook execution sequence from ingress logging through session checks, rate limiting, routing, and security headers.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant L as logging_config (before_request)
    participant S as app.before_request (Auth & Nonce)
    participant R as Flask-Limiter
    participant H as Route Handler
    participant T as Jinja2 / JSON
    participant A as app.after_request (Headers)

    B->>L: HTTP Request
    L->>L: Generate g.request_id & start timer
    L->>S: Forward request
    S->>S: Generate g.csp_nonce & ensure csrf_token
    alt User logged in
        S->>S: Check users.is_banned, session_version, must_change_password
    end
    S->>R: Check route rate limits
    alt Limit exceeded
        R-->>B: 429 Too Many Requests (429.html)
    else Allowed
        R->>H: Dispatch to route handler
        H->>H: verify_csrf() on POST + domain validation + DB query
        H->>T: Render template (auto-escaped) or jsonify()
        T->>A: Response
        A->>A: Attach Cache-Control, CSP (nonce), X-Frame-Options, X-Content-Type-Options, Referrer-Policy
        A-->>B: HTTP Response + X-Request-ID
    end
```

*Explanation:* Every request receives a 12-hex `X-Request-ID` and `g.csp_nonce`. Authenticated sessions are verified against `users` (`is_banned`, `session_version`, and `must_change_password`) before reaching route handlers; `/api/*` endpoints return `401` JSON with `action: "stop_polling"` when stale rather than HTML redirects. `after_request` logs duration/status as JSON and appends cache, CSP, framing, and HSTS headers.

### 5.4 Deployment Architecture
**Title:** Cloud Deployment & CI Flow  
**Caption:** Automated GitHub Actions testing and Render deployment pipeline.

```mermaid
flowchart LR
    Dev["Developer Push (git push origin main)"]
    GH["GitHub Repo (Ibtesam1901/CS50-Final-Project)"]
    CI["GitHub Actions CI (ruff + pytest SQLite & Postgres 16)"]
    RenderBuild["Render Build (pip install -r requirements.txt)"]
    Gunicorn["Render Runtime (Procfile: gunicorn --workers 1 --threads 4)"]
    InitStartup["App Startup (init_db() idempotent migrations)"]
    PG["Render Managed PostgreSQL (DATABASE_URL)"]
    Health["Render Health Check (/healthz)"]

    Dev --> GH
    GH --> CI
    GH -->|"Auto-Deploy on main"| RenderBuild
    RenderBuild --> Gunicorn
    Gunicorn --> InitStartup
    InitStartup --> PG
    RenderBuild -->|"Zero-downtime probe"| Health
```

*Explanation:* Pushing to `main` triggers `.github/workflows/ci.yml` (running `ruff check .` plus `pytest -v` against both SQLite and `postgres:16`) and Render's build. Gunicorn runs `--workers 1 --threads 4 --timeout 60 --graceful-timeout 30` (`Procfile`) so all threads share `memory://` rate-limit buckets if `REDIS_URL` is absent. Render probes `/healthz` to confirm live PostgreSQL connectivity (`db_latency_ms`). Note: if `DATABASE_URL` is omitted on Render, `neighborgrid.db` lives on ephemeral disk and is wiped on every redeploy.

---

## 6. Project Structure

```text
CS50-Final-Project/
├── .env.example                   # Sample environment variables (SECRET_KEY, PORT, DATABASE_PATH, FLASK_ENV)
├── .github/workflows/ci.yml       # GitHub Actions CI: ruff lint + pytest on SQLite and PostgreSQL 16
├── .gitignore                     # Excludes venv, __pycache__, *.db, .env, .pytest_cache
├── DEPLOY.md                      # Step-by-step Render Managed PostgreSQL & env var setup guide
├── Procfile                       # Gunicorn runtime: 1 worker, 4 threads, 60s timeout, 30s graceful-timeout
├── README.md                      # Overview, local setup, cloud notes, and link to technical docs
├── app.py                         # Core Flask app: config, security headers, context processor, 41 SSR/JSON routes
├── config.py                      # Single source of truth for DEFAULT_CITY, DEFAULT_CENTER, SERVICE_BOUNDS, DAVANGERE_LOCALITIES
├── db_helper.py                   # Dual-dialect SQL wrapper (PostgreSQL SQLAlchemy+psycopg / SQLite), SQL idiom translator, timestamp normalizer
├── extensions.py                  # Shared db = create_db() factory preventing circular blueprint imports
├── helpers.py                     # Commercial/PII filters, is_safe_url, jitter_coordinate, decorators, identifier normalization, HMAC, recovery codes, password strength
├── init_db.py                     # Idempotent table creation, column migrations, indexes, ban backfill, Postgres SERIAL sequence sync
├── logging_config.py              # Single-line JSON logger, g.request_id / X-Request-ID middleware, optional Sentry SDK with scrubbing
├── migrate_sqlite_to_postgres.py  # Idempotent, non-destructive SQLite -> PostgreSQL data copy script
├── pyproject.toml                 # pytest configuration (pythonpath=["."]) and ruff lint rules (E, F, W; ignore E501)
├── requirements.txt               # Direct Python dependencies with minimum versions
├── schema.sql                     # Reference SQLite DDL schema (12 tables + indexes + 8 categories)
├── seed.py                        # Production-safe category & optional env-var admin seeder (no demo users)
├── test_constraints.py            # SQLite integrity constraint test (unique username, post_type check, duplicate match)
├── test_suite.py                  # Legacy pre-pytest integration script (uses older Bengaluru fixtures)
├── blueprints/
│   ├── __init__.py                # Package marker
│   └── health.py                  # health_bp Blueprint: /health and /healthz (returns db_latency_ms)
├── docs/
│   ├── TECHNICAL_DOCUMENTATION.md # This complete engineering handbook
│   ├── TECHNICAL_DOCUMENTATION.docx # Exported Word copy (generated before latest commit; regenerate via pandoc for 63bf21c updates)
│   ├── AI_VIDEO_CONTENT_PACK.md   # Complete AI promotional video campaign kit for Davangere launch
│   └── diagrams/*.mmd             # 16 standalone Mermaid diagram definitions
├── static/
│   ├── css/theme.css              # Strict 5-color warm editorial design system, Bootstrap/Leaflet overrides, mobile-first styles
│   ├── og-image.png               # 1200x630 Open Graph / Twitter Card preview image
│   └── js/
│       ├── main.js                # Global polling (10s feed, 18s notifs), relative local time, toasts, mobile drawer, location modal, data-confirm, double-submit guard
│       ├── feed.js                # Feed/Map view toggle, Leaflet pins, live GPS recenter
│       ├── map_page.js            # Dedicated /map page controller, category/urgency filters, fit-bounds
│       ├── post_detail.js         # 3s/15s thread polling, idempotent message POST, Enter-to-send, copy link, post detail Leaflet map + 150m circle
│       ├── post_form.js           # Description 1000-char counter, urgent/emergency notice toggle, geolocation coordinates helper
│       ├── profile_edit.js        # Account details dirty tracking, Discard button, sensitive password prompt toggle, validation
│       └── recovery_codes.js      # Clipboard copy, .txt download, and required checkbox gate
├── templates/
│   ├── layout.html                # Master layout: sticky navbar, mobile drawer, POST logout forms, recovery banner, emergency footer, GPS modal
│   ├── partials/logo.html         # Inline 5-color SVG brand diamond + Davangere subtitle
│   ├── landing.html               # 8-section public landing page rendered on / when logged out
│   ├── index.html                 # Interactive Mohalla Feed + collapsible neighborhood map
│   ├── map.html                   # Full-height interactive Davangere map with filters
│   ├── post_detail.html           # Post details, privacy circle map, owner actions + Repost cooldown UI, responses, private chat, ratings, report modal
│   ├── new_post.html              # Request/offer creation form with non-commercial & public-landmark notices
│   ├── edit_post.html             # Edit form for open posts
│   ├── dashboard.html             # Personal dashboard (my posts, incoming responses, sent offers)
│   ├── profile.html               # Public resident profile (username, locality, helped count, ratings only)
│   ├── profile_edit.html          # Private settings: account edit (30d username cooldown), password change, recovery codes, security log, activity
│   ├── recovery_codes.html        # One-time display of 8 generated recovery codes with Copy/Download/.txt & checkbox gate
│   ├── forgot_password.html       # Self-service password reset via username + single-use recovery code
│   ├── login.html                 # Login page with ?next= support and Forgot password link
│   ├── register.html              # Registration form with field preservation on error & double-submit lock
│   ├── guidelines.html            # Community guidelines & 112/100/108 emergency disclaimer
│   ├── admin_reports.html         # Admin moderation dashboard (dismiss, hide/unhide, delete, ban)
│   ├── apology.html               # Generic status/error card with Return to Feed CTA
│   ├── 403.html                   # Custom 403 Forbidden page
│   ├── 404.html                   # Custom 404 Not Found page
│   ├── 429.html                   # Custom 429 Too Many Requests page
│   └── 500.html                   # Custom 500 Internal Server Error page
└── tests/
    └── test_neighborgrid.py       # Comprehensive pytest suite (31 tests + 1 in test_constraints.py = 32 total)
```

---

## 7. Database Design

### 7.1 Entity-Relationship Diagram
**Title:** NeighborGrid Relational Schema (`erDiagram`)  
**Caption:** All 12 database tables, primary keys, foreign keys, unique constraints, and cardinalities.

```mermaid
erDiagram
    users ||--o{ posts : "creates"
    users ||--o{ matches : "responds_to"
    users ||--o{ reports : "files"
    users ||--o{ ratings : "gives"
    users ||--o{ ratings : "receives"
    users ||--o{ messages : "sends"
    users ||--o{ messages : "receives"
    users ||--o{ recovery_codes : "owns"
    users ||--o{ banned_identifiers : "blocked_by"
    users ||--o{ security_logs : "records"
    users ||--o{ admin_audit_logs : "performs"
    categories ||--o{ posts : "classifies"
    posts ||--o{ matches : "receives"
    posts ||--o{ reports : "flagged_in"
    posts ||--o{ ratings : "rated_on"
    posts ||--o{ messages : "threaded_under"

    users {
        int id PK
        text username UK
        text email UK
        text hash
        text neighborhood
        text pincode
        text phone
        text bio
        real latitude
        real longitude
        int is_admin
        int is_banned
        int email_verified "legacy SQLite col, unused"
        int failed_login_count
        timestamp locked_until
        int session_version
        int must_change_password
        timestamp username_changed_at
        timestamp created_at
    }
    categories {
        int id PK
        text name UK
        text description
        text icon
    }
    posts {
        int id PK
        int user_id FK
        text post_type
        int category_id FK
        text title
        text description
        text urgency
        text neighborhood
        text location_details
        real latitude
        real longitude
        text status
        int is_hidden
        int is_flagged
        timestamp last_reposted_at
        int repost_count
        timestamp expires_at
        timestamp created_at
        timestamp updated_at
        timestamp completed_at
    }
    matches {
        int id PK
        int post_id FK
        int responder_id FK
        text message
        text status
        timestamp created_at
    }
    reports {
        int id PK
        int post_id FK
        int reporter_id FK
        text reason
        timestamp created_at
    }
    ratings {
        int id PK
        int post_id FK
        int rater_id FK
        int recipient_id FK
        int score
        text feedback
        timestamp created_at
    }
    messages {
        int id PK
        int post_id FK
        int sender_id FK
        int receiver_id FK
        text content
        int is_read
        timestamp read_at
        text idempotency_key
        timestamp created_at
    }
    recovery_codes {
        int id PK
        int user_id FK
        text code_hash
        timestamp used_at
        timestamp created_at
    }
    banned_identifiers {
        int id PK
        int user_id FK
        text identifier_type
        text identifier_hash
        timestamp created_at
    }
    ip_rate_limits {
        int id PK
        text ip_address
        text action
        int attempts
        timestamp window_start
    }
    security_logs {
        int id PK
        int user_id FK
        text event
        text details
        timestamp created_at
    }
    admin_audit_logs {
        int id PK
        int admin_id FK
        text action
        text target_type
        int target_id
        text reason
        timestamp created_at
    }
```

### 7.2 Complete Column-by-Column Data Dictionary

#### `users`
| Column | Type | Constraints / Default | Purpose & Usage |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` / `SERIAL` | `PRIMARY KEY` | Unique internal user identifier stored in Flask `session["user_id"]`. |
| `username` | `TEXT` | `NOT NULL UNIQUE` | Public display name (`3–20` alphanumeric/underscore); case-insensitive uniqueness enforced in Python (`LOWER(username)`). |
| `email` | `TEXT` | `UNIQUE` | Private contact/recovery email; normalized (trimmed/lowercase + Gmail dot/`+tag` check); never shown to other users. |
| `hash` | `TEXT` | `NOT NULL` | Werkzeug `scrypt` password hash. |
| `neighborhood` | `TEXT` | `NOT NULL` | Resident's Davangere locality (e.g., `Vidyanagar, Davangere`). |
| `pincode` | `TEXT` | Nullable | Optional 6-digit Indian PIN code (validated `^\d{6}$` on `/register`). |
| `phone` | `TEXT` | Nullable | Private phone/WhatsApp number; normalized for ban/duplicate checks; never shown publicly. |
| `bio` | `TEXT` | Nullable | Short resident bio displayed on `/profile/<username>`. |
| `latitude`, `longitude` | `REAL` / `DOUBLE PRECISION` | Nullable | User coordinates validated within `SERVICE_BOUNDS` (`14.35–14.58°N, 75.82–76.02°E`). |
| `is_admin` | `INTEGER` | `NOT NULL DEFAULT 0` | `1` grants moderator privileges (`@admin_required`). |
| `is_banned` | `INTEGER` | `NOT NULL DEFAULT 0` | `1` blocks login and invalidates sessions immediately. |
| `email_verified` | `INTEGER` | `NOT NULL DEFAULT 0` (SQLite `schema.sql` only) | Legacy column retained non-destructively after OTP removal (`888bb3f`); unused by application logic. |
| `failed_login_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Consecutive failed login or recovery attempts; triggers 15-min lock at `5`. |
| `locked_until` | `TIMESTAMP` | Nullable (UTC) | UTC expiry timestamp for brute-force account lockout. |
| `session_version` | `INTEGER` | `NOT NULL DEFAULT 1` | Incremented on password reset, password change, or ban to invalidate old cookies. |
| `must_change_password` | `INTEGER` | `NOT NULL DEFAULT 0` | Set to `1` by admin password reset; redirects user to `/profile/edit#change-password`. |
| `username_changed_at` | `TIMESTAMP` | Nullable (UTC) | Enforces 30-day cooldown between username changes on `/profile/edit`. |
| `created_at` | `TIMESTAMP` | `DEFAULT CURRENT_TIMESTAMP` | Account creation timestamp (UTC). |

#### `categories` & `posts`
- **`categories`**: `id` (PK), `name` (`NOT NULL UNIQUE`), `description`, `icon` (Font Awesome class). 8 fixed Indian mutual-aid categories seeded idempotently by `init_db.py`.
- **`posts`**: `id` (PK), `user_id` (FK `ON DELETE CASCADE`), `post_type` (`CHECK IN ('request','offer')`), `category_id` (FK), `title`, `description`, `urgency` (`'standard'`/`'urgent'`), `neighborhood`, `location_details`, `latitude`, `longitude`, `status` (`'open'`/`'in_progress'`/`'completed'`/`'cancelled'`), `is_hidden` (`0`), `is_flagged` (`0`), `last_reposted_at`, `repost_count` (`0`), `expires_at`, `created_at`, `updated_at`, `completed_at`.
  - **Indexes**: `idx_posts_feed(neighborhood, status, is_hidden, urgency, created_at)`, `idx_posts_status`, `idx_posts_category`, `idx_posts_created`, `idx_posts_updated`, `idx_posts_user`.

#### `matches`, `reports`, `ratings`, `messages`
- **`matches`**: `id` (PK), `post_id` (FK), `responder_id` (FK), `message`, `status` (`pending`/`accepted`/`declined`), `created_at`, `UNIQUE(post_id, responder_id)`. Indexes: `idx_matches_post`, `idx_matches_responder`.
- **`reports`**: `id` (PK), `post_id` (FK), `reporter_id` (FK), `reason`, `created_at`, `UNIQUE(post_id, reporter_id)`.
- **`ratings`**: `id` (PK), `post_id` (FK), `rater_id` (FK), `recipient_id` (FK), `score` (`1..5`), `feedback`, `created_at`, `UNIQUE(post_id, rater_id)`.
- **`messages`**: `id` (PK), `post_id` (FK), `sender_id` (FK), `receiver_id` (FK), `content`, `is_read` (`0`), `read_at`, `idempotency_key`, `created_at`. Indexes: `idx_messages_post`, `idx_messages_thread(post_id, id)`, `idx_messages_receiver(receiver_id, is_read)`.

#### Security, Recovery & Governance Tables
- **`recovery_codes`**: `id` (PK), `user_id` (FK), `code_hash` (`pbkdf2:sha256:100000`), `used_at`, `created_at`. Index: `idx_recovery_user(user_id, used_at)`.
- **`banned_identifiers`**: `id` (PK), `user_id` (FK), `identifier_type` (`'email'`/`'phone'`), `identifier_hash` (HMAC-SHA256 hex), `created_at`, `UNIQUE(identifier_type, identifier_hash)`.
- **`ip_rate_limits`**: `id` (PK), `ip_address`, `action` (`'login'`/`'register'`/`'forgot_password'`), `attempts`, `window_start`, `UNIQUE(ip_address, action)`.
- **`security_logs`**: `id` (PK), `user_id` (FK), `event` (`account_registered`, `password_reset_recovery_code`, `email_changed`, `phone_changed`, `username_changed`, `password_changed`, `recovery_codes_regenerated`, `admin_password_reset`), `details`, `created_at`. Index: `idx_security_user(user_id, created_at)`.
- **`admin_audit_logs`**: `id` (PK), `admin_id` (FK), `action` (`dismiss_report`, `hide_post`, `unhide_post`, `delete_post`, `ban_user`, `unban_user`, `admin_reset_password`), `target_type`, `target_id`, `reason`, `created_at`. Index: `idx_audit_admin(admin_id, created_at)`.

### 7.3 Migration Approach, Data Lifecycle & Privacy Design
- **Migrations (`init_db.py`)**: Runs automatically at import time in `app.py`. Creates tables with `IF NOT EXISTS`, inspects missing columns via `PRAGMA table_info` (SQLite) or `ADD COLUMN IF NOT EXISTS` (Postgres), drops legacy `email_otps`, backfills `banned_identifiers` from `users WHERE is_banned = 1`, and resynchronizes all 12 PostgreSQL `SERIAL` sequences (`pg_get_serial_sequence`) so migrated or restored data never triggers primary-key collisions.
- **Data Lifecycle**: Users/posts use cascading foreign keys (`ON DELETE CASCADE`); soft moderation sets `posts.is_hidden=1` or `users.is_banned=1`; permanent deletion happens on `/post/<id>/delete` or `/admin/post/<id>/delete`. Open posts older than 14 days expire from the public feed unless renewed via `/post/<id>/repost`.
- **Privacy Design**: `/profile/<username>` selects only `id, username, neighborhood, bio, is_admin, created_at`. Feed and `/api/posts` expose only `username`, `neighborhood`, `location_details` (landmark), and jittered coordinates (`~110m`). Emails, phones, password hashes, recovery codes, and logs remain strictly private.

---

## 8. Feature-by-Feature Documentation

### 8.1 Registration, Login & Session Management
- **Purpose:** Instant account creation for Davangere residents with abuse/ban prevention and immediate recovery-code issuance.
- **Routes & Templates:** `GET, POST /register` (`register.html`), `GET, POST /recovery-codes` (`recovery_codes.html`), `GET, POST /login` (`login.html`), `POST /logout`.
- **JavaScript:** `main.js` (`data-disable-on-submit` locks the submit button to prevent mobile double-taps), `recovery_codes.js` (Copy, Download `.txt`, checkbox gate).
- **Tables Touched:** `users`, `recovery_codes`, `ip_rate_limits`, `banned_identifiers`, `security_logs`.
- **WHAT / WHY / HOW:**
  - *WHAT:* Validates username (`^[A-Za-z0-9_]{3,20}$`), email (`EMAIL_REGEX`, `<=80` chars), 6-digit PIN (`^\d{6}$`), password (`>=8` chars, >=1 letter + >=1 number via `validate_password_strength`), normalized duplicate/banned email & phone (`_check_banned_or_duplicate_identifiers`), and Davangere `SERVICE_BOUNDS`.
  - *WHY:* Email OTP was removed (`888bb3f`) because free-tier delivery failures blocked signups. Later fixes (`690bb1e`, `9823c45`, `63bf21c`) eliminated dead-end `400` error pages on `/register`, sped up recovery-code hashing from `scrypt` (`~3.5s`) to `pbkdf2:sha256:100000` (`~150ms`), prevented mobile double-submit, and auto-healed out-of-sync Postgres `users_id_seq` sequences so genuine DB exceptions are never masked as `"Username or email already registered"`.
  - *HOW:* On validation errors, `_reg_error(msg, status)` flashes `msg` and re-renders `register.html` with `form_data=request.form` preserved. Successful signup generates 8 `XXXXX-XXXXX` codes (`RECOVERY_ALPHABET`), creates a 7-day `session.permanent = True` cookie (`HttpOnly`, `SameSite=Lax`, `Secure` in production) with `session_version=1`, and redirects to `/recovery-codes`. Remembered sessions persist for 7 days via `PERMANENT_SESSION_LIFETIME = timedelta(days=7)`; `/login` validates `next` via `is_safe_url()` and enforces 5-failure/15-min lockout (`locked_until`).

```mermaid
flowchart TD
    Start(["Visitor opens /register"])
    DoubleTap["Client JS locks button (data-disable-on-submit='Creating account...')"]
    Submit["POST /register (CSRF + ip_rate_limits + 10/min limiter)"]
    ValFields{"Valid username, email, 6-digit PIN, strong password, Davangere bounds?"}
    ValBan{"Banned or duplicate normalized email/phone?"}
    InsertUser["INSERT users (auto-heals stale Postgres users_id_seq on pkey error)"]
    StoreCodes["Hash 8 recovery codes (pbkdf2:sha256:100000) + security_logs"]
    ShowCodes["Redirect /recovery-codes (one-time Copy / Download .txt)"]
    ConfirmCodes["POST /recovery-codes (checkbox saved_confirmed=on)"]
    HomeFeed["Authenticated Feed (/)"]

    Start --> DoubleTap --> Submit --> ValFields
    ValFields -->|"No"| Inline400["Re-render register.html (400) with form_data preserved"]
    ValFields -->|"Yes"| ValBan
    ValBan -->|"Yes"| Inline403["Re-render register.html (403/400) + record ip_rate_limits"]
    ValBan -->|"No"| InsertUser --> StoreCodes --> ShowCodes --> ConfirmCodes --> HomeFeed
```

### 8.2 Request & Offer Posts (`/post/new`, `/post/<id>/edit`)
- **WHAT / WHY / HOW:** Residents create `request` or `offer` posts across 8 seeded categories (`Tools & Ghar Ka Samaan`, `Tuition & Skill Sharing`, `Rides & Local Errands`, `Pet Care & Feeding`, `Household & Shifting Help`, `Emergency Aid & Blood Request`, `Books & UPSC / Exam Prep`, `Garden, Plants & Food Sharing`) with `standard` or `urgent` urgency. `check_commercial_content()` rejects monetary terms (`COMMERCIAL_KEYWORDS`), `check_private_address()` blocks accidental house/flat numbers (`ADDRESS_PATTERNS`) unless `confirm_landmark` is checked, and `is_within_service_area()` enforces Davangere bounds. `post_form.js` adds a 1000-char counter, urgent/emergency banner toggle (`112/100/108`), and HTML5 geolocation lookup.

### 8.3 Post Lifecycle State Machine
- **WHAT / WHY / HOW:** Strict server-side state transitions enforce that only `open` posts accept offers or edits, accepting one match declines rivals and sets `status='in_progress'`, completion requires `status=='in_progress'` (`completed_at=CURRENT_TIMESTAMP`), and cancelling works only for `open` or `in_progress`.

```mermaid
stateDiagram-v2
    [*] --> open : POST /post/new
    open --> open : POST /post/<id>/edit or /repost (24h cooldown, max 3)
    open --> in_progress : POST /match/<id>/accept (owner accepts helper)
    open --> cancelled : POST /post/<id>/cancel (owner)
    in_progress --> completed : POST /post/<id>/complete (owner)
    in_progress --> cancelled : POST /post/<id>/cancel (owner)
    completed --> [*] : Ratings unlocked
    cancelled --> [*]

    note right of open
        Admin can set is_hidden=1 (/admin/post/<id>/hide)
        or restore is_hidden=0 (/admin/post/<id>/unhide).
        Owner or Admin can permanently DELETE (/post/<id>/delete).
    end note
```

### 8.4 Community Feed, Search & Live Filtering (`/`, `/feed`, `/api/posts`)
- **WHAT / WHY / HOW:** `_render_feed()` renders `index.html` with server-side filters (`q`, `type`, `category`, `urgency`, `locality`, `radius`, `sort`: newest/urgent/nearest) using `haversine_km()` distance calculation and 14-day active window (`datetime('now', '-14 days')`). `feed.js` toggles between Feed and Map views and calls `/api/posts` with optional viewer `lat`/`lng`. Logged-out visitors see `landing.html` at `/` and the feed at `/feed`.

### 8.5 Live Updates Without Page Reload (`main.js`, `post_detail.js`)
- **WHAT / WHY / HOW:** Render free-tier sync/threaded Gunicorn workers do not support persistent WebSockets without extra broker infrastructure (`README.md`). Instead, NeighborGrid uses Page-Visibility-API-aware short polling:
  - `/api/posts/updates` every **10s** (`main.js`, `60/min` limit) shows a clickable banner when new/updated posts arrive.
  - `/api/notifications/summary` every **18s** (`main.js`, `60/min` limit) updates navbar/drawer badges, `(N) NeighborGrid` document title, and toast alerts.
  - `/api/threads/<id>/messages?after=<lastMessageId>` every **3s** when active (**15s** when tab is hidden, `post_detail.js`). Polling stops gracefully on `401`.

### 8.6 Post Detail, Matching, Completion & Ratings
- **Routes:** `GET /post/<id>`, `POST /post/<id>/respond` (`15/min`), `POST /match/<id>/accept`, `POST /match/<id>/decline`, `POST /post/<id>/complete`, `POST /post/<id>/cancel`, `POST /post/<id>/delete`, `POST /post/<id>/rate`.
- **WHAT / WHY / HOW:** Non-owners submit offers on `open` posts (`UNIQUE(post_id, responder_id)`). Accepting unlocks private chat (`can_chat`) while keeping emails/phones hidden (`post_detail.html`). Once `completed`, both owner and accepted responder can submit a 1–5 star rating and review (`ratings` table, `UNIQUE(post_id, rater_id)`).

### 8.7 Private 1-to-1 Messaging
- **Routes:** `POST /post/<id>/messages` (`30/min`), `GET /api/threads/<id>/messages` (`60/min`).
- **WHAT / WHY / HOW:** Both endpoints enforce participant authorization: `403` for anyone except the post owner or accepted responder (verified by `test_non_participant_gets_403_on_chat`). Client sends a unique `idempotency_key` to prevent duplicate inserts on slow networks. Timestamps emit ISO UTC strings ending in `Z` formatted by `main.js` `window.formatLocalTime()` into viewer local time (e.g. IST `Asia/Kolkata`).

### 8.8 Personal Dashboard (`/dashboard`)
- **WHAT / WHY / HOW:** `@login_required` page rendering `dashboard.html` with 3 sections: My Posts (with edit/complete/cancel/delete actions), Pending Incoming Offers (accept/decline directly), and Offers I Sent.

### 8.9 Neighbourhood Map (`/map`, `map_page.js`)
- **WHAT / WHY / HOW:** Full-height Leaflet 1.9.4 map (`#fullMohallaMap`) centered on `DEFAULT_CENTER` (`14.4644, 75.9218`, zoom `13`), loading `/api/posts` jittered pins with category/urgency filters, `fitBounds`, OSM attribution, and a `#mapTileError` fallback banner if OSM tiles are blocked.

### 8.10 Repost Cooldown & Cap (`POST /post/<id>/repost`)
- **WHAT / WHY / HOW:** Prevents feed-bumping spam and status manipulation (`234577a`). Rejects non-owners/banned users (`403`), non-open or hidden posts (`409`), posts with `repost_count >= 3` (`409`), or reposts within 24 hours of `last_reposted_at` (`409` with remaining hours/minutes), and applies `@limiter.limit("5 per hour")` (`429`). `post_detail.html` hides Repost when closed/hidden and disables the button with cooldown tooltip text.

### 8.11 Profile & Profile Editing (`/profile`, `/profile/edit`, `/profile/password`, `/profile/recovery-codes`, `/profile/<username>`)
- **WHAT / WHY / HOW:** `/profile/<username>` shows strictly non-PII public reputation (`username`, `neighborhood`, `bio`, `helped_count`, ratings). `/profile` redirects to `/profile/edit` (`20/hr` limit), styled in 5-color cards (`profile_edit.html`, `profile_edit.js`): Account Details (30-day username cooldown via `username_changed_at`, `check_private_address` locality check, current-password requirement + banned/duplicate check for email/phone changes, dirty-state Save/Discard buttons), Change Password (`10/hr`, bumps `session_version` while updating current cookie so other sessions log out), Security Card (remaining recovery codes, regenerate requiring password `5/hr`, recent `security_logs`, POST logout), Activity Summary, and palette initials avatar.

### 8.12 Password Recovery & Admin-Assisted Reset (`/recovery-codes`, `/forgot-password`, `/admin/user/<id>/reset-password`)
- **WHAT / WHY / HOW:** Replaces external email OTP while preventing lockouts. `/forgot-password` (`5/hr` + `ip_rate_limits` + `users.locked_until`) checks submitted `XXXXX-XXXXX` code against unused `recovery_codes`, marks `used_at`, updates `hash`, increments `session_version`, logs `password_reset_recovery_code`, and flashes remaining unused code count. Existing users with 0 unused codes see an alert banner in `layout.html` linking to `/profile/edit#security`. As a last-resort fallback, admins can trigger `POST /admin/user/<id>/reset-password`, generating a one-time temp password and setting `must_change_password=1`.

### 8.13 Admin Moderation Panel (`/admin/reports`, `dismiss`, `hide`, `unhide`, `delete`, `ban`, `unban`, `reset-password`)
- **WHAT / WHY / HOW:** Every `@admin_required` state change validates CSRF, mutates state, and calls `_log_admin_action()` into `admin_audit_logs`. Banning computes HMAC-SHA256 digests of normalized email (lowercase + Gmail dot/`+tag` strip) and phone (last 10 digits) into `banned_identifiers`, hides all user posts, and bumps `session_version`; unbanning clears `is_banned` and removes `banned_identifiers`.

### 8.14 Landing Page, Guidelines, Health & Error Pages
- **`/` (`landing.html` for visitors):** 8 sections (sticky nav, hero + preview card, DB-backed trust strip hidden when `0`, 3-step *How it works*, 6-card features grid, live preview of 4 latest open posts, safety/112 notice, CTA band + footer).
- **`/guidelines` (`guidelines.html`):** Mutual-aid rules, privacy notice, and **112 / 100 / 108** emergency disclaimer.
- **`/health` & `/healthz` (`blueprints/health.py`):** Liveness JSON & DB readiness JSON with `db_latency_ms` (`200` / `503`).
- **Error Templates:** Custom 5-color styled `403.html`, `404.html`, `429.html`, `500.html`, and `apology.html`.

---

## 9. Complete Route Reference

*(Covers all 43 routes across `app.py` (41) and `blueprints/health.py` (2).)*

| # | Method(s) | Route | Auth | Role | CSRF | Rate Limit | Response | Description |
| :---: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `GET` | `/health` | No | Any | No | Global | JSON | Liveness check (`200`) |
| 2 | `GET` | `/healthz` | No | Any | No | Global | JSON | DB connectivity + `db_latency_ms` (`200`/`503`) |
| 3 | `GET` | `/` | No | Any | No | Global | HTML | `landing.html` (anon) or `index.html` (auth) |
| 4 | `GET` | `/feed` | No | Any | No | Global | HTML | `index.html` interactive community feed |
| 5 | `GET` | `/map` | No | Any | No | Global | HTML | `map.html` full-height Davangere Leaflet map |
| 6 | `POST` | `/api/user/location` | No | Any | Yes | Global | JSON | Validate bounds & store coords/locality |
| 7 | `GET` | `/api/posts` | No | Any | No | Global | JSON | Filtered open posts with ~100m jitter |
| 8 | `GET` | `/api/posts/updates` | No | Any | No | `60/min` | JSON | Feed polling counts (`since`) |
| 9 | `GET` | `/api/notifications/summary` | No | Any | No | `60/min` | JSON | Unread messages & pending offers count |
| 10 | `GET` | `/api/threads/<int:post_id>/messages` | Yes | Participant | No | `60/min` | JSON | Thread polling + mark incoming read |
| 11 | `GET, POST` | `/register` | No | Any | Yes | `10/min` + IP | HTML / Redirect | Register user & show recovery codes |
| 12 | `GET, POST` | `/recovery-codes` | Yes | Owner | Yes | Global | HTML / Redirect | One-time recovery codes confirmation |
| 13 | `GET, POST` | `/forgot-password` | No | Any | Yes | `5/hr` + IP | HTML / Redirect | Recovery-code password reset |
| 14 | `GET, POST` | `/login` | No | Any | Yes | `10/min` + IP | HTML / Redirect | Login with 5-fail lockout & `?next=` |
| 15 | `POST` | `/logout` | No | Any | Yes | Global | Redirect `/` | Clear session (`GET` returns `405`) |
| 16 | `GET` | `/guidelines` | No | Any | No | Global | HTML | Safety guidelines & emergency disclaimer |
| 17 | `GET, POST` | `/post/new` | Yes | User | Yes | `20/min` | HTML / Redirect | Create post (commercial & PII filters) |
| 18 | `GET` | `/post/<int:post_id>` | No | Any | No | Global | HTML | Post detail, map circle, offers, chat |
| 19 | `POST` | `/post/<int:post_id>/messages` | Yes | Participant | Yes | `30/min` | JSON / Redirect | Send chat message (`idempotency_key`) |
| 20 | `POST` | `/post/<int:post_id>/rate` | Yes | Participant | Yes | Global | Redirect | Submit 1–5 star rating after completion |
| 21 | `POST` | `/post/<int:post_id>/respond` | Yes | Non-owner | Yes | `15/min` | Redirect | Submit help offer/request response |
| 22 | `POST` | `/match/<int:match_id>/accept` | Yes | Owner | Yes | Global | Redirect | Accept match, decline rivals, start chat |
| 23 | `POST` | `/match/<int:match_id>/decline` | Yes | Owner | Yes | Global | Redirect | Decline match (`403` non-owner) |
| 24 | `POST` | `/post/<int:post_id>/complete` | Yes | Owner | Yes | Global | Redirect | Mark `in_progress` post `completed` |
| 25 | `POST` | `/post/<int:post_id>/cancel` | Yes | Owner | Yes | Global | Redirect | Cancel `open`/`in_progress` post |
| 26 | `POST` | `/post/<int:post_id>/delete` | Yes | Owner/Admin | Yes | Global | Redirect | Permanently delete post |
| 27 | `POST` | `/post/<int:post_id>/repost` | Yes | Owner | Yes | `5/hr` (user) | Redirect | Renew open post (24h cooldown, max 3) |
| 28 | `GET, POST` | `/post/<int:post_id>/edit` | Yes | Owner | Yes | Global | HTML / Redirect | Edit open post (filtered & bounded) |
| 29 | `GET` | `/dashboard` | Yes | User | No | Global | HTML | Personal activity & pending offers |
| 30 | `GET` | `/profile` | Yes | User | No | Global | Redirect | Redirects to `/profile/edit` |
| 31 | `GET, POST` | `/profile/edit` | Yes | Owner | Yes | `20/hr` (user) | HTML / Redirect | Edit username/email/phone/area |
| 32 | `POST` | `/profile/password` | Yes | Owner | Yes | `10/hr` (user) | Redirect | Change password & revoke other sessions |
| 33 | `POST` | `/profile/recovery-codes` | Yes | Owner | Yes | `5/hr` (user) | Redirect | Regenerate 8 recovery codes |
| 34 | `GET` | `/profile/<username>` | No | Any | No | Global | HTML | Public profile (username & stats only) |
| 35 | `POST` | `/post/<int:post_id>/report` | Yes | User | Yes | `5/min` | Redirect | Report post & flag at threshold |
| 36 | `GET` | `/admin/reports` | Yes | Admin | No | Global | HTML | Admin moderation dashboard |
| 37 | `POST` | `/admin/report/<int:report_id>/dismiss` | Yes | Admin | Yes | Global | Redirect | Dismiss report & audit log |
| 38 | `POST` | `/admin/post/<int:post_id>/hide` | Yes | Admin | Yes | Global | Redirect | Hide post & audit log |
| 39 | `POST` | `/admin/post/<int:post_id>/unhide` | Yes | Admin | Yes | Global | Redirect | Restore post & audit log |
| 40 | `POST` | `/admin/post/<int:post_id>/delete` | Yes | Admin | Yes | Global | Redirect | Delete post & audit log |
| 41 | `POST` | `/admin/user/<int:user_id>/ban` | Yes | Admin | Yes | Global | Redirect | Ban user, HMAC identifiers, revoke sessions |
| 42 | `POST` | `/admin/user/<int:user_id>/unban` | Yes | Admin | Yes | Global | Redirect | Unban user & delete `banned_identifiers` |
| 43 | `POST` | `/admin/user/<int:user_id>/reset-password` | Yes | Admin | Yes | Global | Redirect | Issue temp password (`must_change_password=1`) |

---

## 10. Security Architecture

### 10.1 Defense-in-Depth Architecture
**Title:** NeighborGrid 5-Layer Defense-in-Depth Model  
**Caption:** Stacked transport, rate-limit, session, authorization, and data controls protecting every request.

```mermaid
flowchart LR
    L1["1. Transport & Headers (HTTPS, HSTS, strict CSP + nonce, X-Frame-Options: DENY)"]
    L2["2. Rate Limiting & Lockout (Flask-Limiter, ip_rate_limits, 5-fail/15m lockout)"]
    L3["3. Session & CSRF (HttpOnly/SameSite=Lax/Secure, session_version, verify_csrf)"]
    L4["4. Authorization & Privacy (@login_required, @admin_required, 403 checks, ~100m jitter)"]
    L5["5. Data & Content Safety (Parameterized SQL, Commercial/PII filters, HMAC banned_identifiers)"]

    L1 --> L2 --> L3 --> L4 --> L5
```

*Explanation:* Security is enforced sequentially from TLS/headers down to database parameterization. Even if a browser bypasses client checks, server-side decorators, `verify_csrf()`, `session_version`, participant queries, and parameterized `?`/`:pN` SQL prevent tampering.

### 10.2 Security Controls Verification Matrix
- **CSRF Protection:** `ensure_csrf_token_and_valid_session()` populates a 16-byte `secrets.token_hex(16)` token; `verify_csrf()` checks `request.form`, `X-CSRFToken` header, or JSON body on every `POST` route including `/logout`.
- **Password & Code Hashing:** Passwords use Werkzeug `scrypt` (`generate_password_hash`); recovery codes use `pbkdf2:sha256:100000` (`_store_recovery_codes`) so generating 8 codes stays under ~150ms.
- **Session Cookies & Revocation:** `PERMANENT_SESSION_LIFETIME = 7 days`, `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `SESSION_COOKIE_SECURE = True` when `IS_PRODUCTION`. Password changes, resets, and bans increment `session_version`, immediately invalidating stale cookies in `before_request`.
- **Rate Limiting & Single-Worker Rationale:** Global limits (`300/hr`, `60/min`) + per-route limits backed by `RATELIMIT_STORAGE_URI` / `REDIS_URL` or `memory://` (with startup warning). `Procfile` runs `--workers 1 --threads 4` so in-memory limiter buckets are shared across threads; `users.locked_until` and `ip_rate_limits` persist across restarts in SQL.
- **HTTP Security Headers & Strict CSP:** Zero `'unsafe-inline'` in `script-src`; uses `'nonce-<per_request>'`, `object-src 'none'`, `frame-ancestors 'none'`, `base-uri 'self'`, `form-action 'self'`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and HSTS (`max-age=31536000; includeSubDomains`).

### 10.3 Security Issues Found & Remediation Status

| Issue Found | Status | Verification & Code Evidence |
| :--- | :---: | :--- |
| Repost abuse & status bypass | **FIXED** | Enforces owner (`403`), `open` & visible (`409`), 24h cooldown, max 3 reposts, `5/hr` limit (`429`). Verified by `test_repost_protections`. |
| Multi-worker rate-limit bypass | **FIXED** | `Procfile` uses `--workers 1 --threads 4`; Redis env support; persistent DB `locked_until` & `ip_rate_limits`. Verified by `test_account_lockout_after_5_failed_logins`. |
| Missing account recovery | **FIXED** | 8 recovery codes on signup + `/forgot-password` + existing-user banner + `/profile/edit#security` + admin temp-password reset. Verified by `test_recovery_codes_and_forgot_password`. |
| Banned users re-registering | **FIXED** *(with inherent fresh-ID limitation)* | HMAC-SHA256 `banned_identifiers` with Gmail dot/`+tag` & 10-digit phone normalization; blocks banned & duplicate identifiers. Cannot stop a determined attacker using a brand-new email & phone. Verified by `test_banned_user_identifiers_blocked_and_unban`. |
| Logout via GET without CSRF | **FIXED** | `/logout` is `POST`-only with `verify_csrf()`; all navbar/drawer/profile controls use POST forms. Verified by `test_logout_post_only_with_csrf_and_strict_csp`. |
| CSP `'unsafe-inline'` scripts | **FIXED** | All `<script>` logic moved to `static/js/*.js`; all `on*=` handlers replaced; `script-src` enforces `'nonce-...'`. Verified by `test_logout_post_only_with_csrf_and_strict_csp`. |

---

## 11. Frontend & UI/UX Design System

### 11.1 Color Tokens (`static/css/theme.css`)
Zero pure white (`#fff`/`#ffffff`) or pure black (`#000`) is used anywhere in CSS; `.bg-white`, `.text-white`, `.text-dark` Bootstrap classes are overridden to warm brand tokens.

| Category | Token | Exact Value | Usage |
| :--- | :--- | :--- | :--- |
| Core Brand | `--cambridge-blue` | `#A1B5A8` | Offer badges, success/info tones |
| Core Brand | `--khaki` | `#CBB093` | Borders, dividers, secondary chips |
| Core Brand | `--fawn` | `#DFA477` | Active navbar accent, urgency/warning badges |
| Core Brand | `--redwood` | `#A4624D` | Request highlights, warm structural accents |
| Core Brand | `--almond` | `#F5DFC5` | Global page background, light text on dark bars |
| Derived Light | `--almond-50` | `#FBF1E4` | Card, modal, dropdown, input, and table surfaces |
| Derived Light | `--almond-100` | `#F8E8D4` | Secondary subtle section bands & zebra striping |
| Derived Dark | `--redwood-600` | `#8D4F3D` | Hover / secondary interactive accent |
| Derived Dark | `--redwood-700` | `#7A3F30` | Primary buttons, links, error headings |
| Derived Dark | `--redwood-800` | `#592D22` | Elevated surface cards inside dark bands |
| Derived Dark | `--redwood-900` | `#3A1F17` | Top navbar, footer background, primary body ink |
| Alpha Tints | `--cambridge-blue-100/-300`, `--khaki-200/-400`, `--fawn-300`, `--redwood-100/-200` | `rgba(...)` from above hues | Focus rings, badge fills, soft card hovers |

> **Legacy Palette Audit:** A check of `templates/` and `static/` confirms **zero remaining `--color-dark-green` / `--color-moss-green` / `--color-beige` / `--color-rosy-brown` tokens**; all were converted to `--redwood-*`, `--almond`, `--cambridge-blue`, and `--fawn`.

### 11.2 Typography, Spacing, Accessibility & Navigation
- **Typography:** `--font-display: 'Fraunces', Georgia, serif`; `--font-sans: 'DM Sans', system-ui, sans-serif`.
- **Scale & Shape:** Spacing `--space-1: 4px` through `--space-8: 64px`; radii `6px`, `10px`, `14px`; warm shadows `--shadow-sm/md/lg` using `rgba(58, 31, 23, ...)`.
- **Responsive & A11y:** Mobile-first grid (`320px` to `1920px+`), `<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">`, `100dvh`, `env(safe-area-inset-*)`, `>= 44x44px` tap targets, `16px` mobile inputs, slide-in `#mobileDrawer` with reachable `#mobileLogoutLink` POST button, skip link, and `@media (prefers-reduced-motion: reduce)`.

### 11.3 UI Navigation Flow
**Title:** Page-to-Page Navigation Graph  
**Caption:** Navigation paths across visitor, resident, and moderator views.

```mermaid
flowchart TD
    Landing["/ (Landing Page for Visitors)"]
    Feed["/feed or / (Feed for Logged-in Users)"]
    Map["/map (Davangere Interactive Map)"]
    Guidelines["/guidelines (Safety & Rules)"]
    Login["/login"]
    Forgot["/forgot-password"]
    Register["/register"]
    RecCodes["/recovery-codes (One-Time)"]
    NewPost["/post/new"]
    PostDetail["/post/<id> (Details + Chat + Ratings)"]
    Dashboard["/dashboard (My Posts & Offers)"]
    ProfileEdit["/profile/edit (Settings & Security)"]
    PublicProf["/profile/<username>"]
    Admin["/admin/reports (Admin Only)"]

    Landing --> Feed
    Landing --> Map
    Landing --> Guidelines
    Landing --> Login
    Landing --> Register
    Login --> Forgot
    Register --> RecCodes --> Feed
    Login --> Feed
    Feed --> NewPost
    Feed --> PostDetail
    Feed --> Map
    Feed --> Dashboard
    Feed --> ProfileEdit
    ProfileEdit --> PublicProf
    Feed --> Admin
```

---

## 12. Key Workflows with Diagrams

All 9 required workflow diagrams are maintained as standalone `.mmd` sources in `docs/diagrams/` and cover:
1. **Registration & First Login:** Section 8.1 (`07-auth-and-registration.mmd`)
2. **Forgot Password Recovery:** `08-password-recovery-sequence.mmd` (below)
3. **Post, Respond, Complete & Rate:** `09-post-respond-complete-sequence.mmd` (below)
4. **Private Messaging:** `10-messaging-sequence.mmd` (below)
5. **Live Update Polling:** `11-live-polling-sequence.mmd` (below)
6. **Admin Ban & Identifier Hashing:** `12-admin-moderation-flow.mmd` (below)
7. **Repost Cooldown & Caps:** `13-repost-flow.mmd` (below)
8. **Deployment Pipeline:** Section 5.4 (`04-deployment-architecture.mmd`)
9. **Application Startup Sequence:** `16-startup-sequence.mmd` (below)

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant App as Flask (/forgot-password)
    participant DB as Database

    U->>App: POST /forgot-password (username, recovery_code, new_password)
    App->>App: verify_csrf() & check IP rate limit (5/hour)
    App->>DB: SELECT user & check locked_until
    App->>DB: SELECT unused recovery_codes (used_at IS NULL)
    App->>App: check_password_hash(code_hash, submitted_code)
    alt Invalid username or code
        App->>DB: Increment failed_login_count (lock 15m at 5) + ip_rate_limits
        App-->>U: 403 Generic error
    else Valid recovery code
        App->>DB: UPDATE recovery_codes SET used_at = CURRENT_TIMESTAMP
        App->>DB: UPDATE users SET hash=?, session_version=session_version+1, failed_login_count=0
        App->>DB: INSERT security_logs ('password_reset_recovery_code')
        App-->>U: 302 Redirect /login with remaining code count flash
    end
```

```mermaid
sequenceDiagram
    autonumber
    participant O as Post Owner
    participant H as Neighbour (Helper)
    participant App as Flask App
    participant DB as Database

    O->>App: POST /post/new (filters: commercial + private address + Davangere bounds)
    App->>DB: INSERT posts (status='open')
    H->>App: POST /post/<id>/respond (offer message)
    App->>DB: INSERT matches (status='pending')
    O->>App: POST /match/<match_id>/accept
    App->>DB: UPDATE matches (accepted / declined) & posts (status='in_progress')
    Note over O,H: Private 1-to-1 chat unlocked
    O->>App: POST /post/<id>/complete
    App->>DB: UPDATE posts (status='completed', completed_at=NOW)
    O->>App: POST /post/<id>/rate (score 1-5 + review)
    App->>DB: INSERT ratings
```

```mermaid
sequenceDiagram
    autonumber
    participant S as Sender (Owner or Accepted Helper)
    participant JS as post_detail.js
    participant App as Flask (/post/<id>/messages)
    participant DB as Database

    S->>JS: Types message & presses Enter / Send
    JS->>App: POST JSON (content, idempotency_key, csrf_token)
    App->>App: @login_required + @limiter(30/min) + verify_csrf()
    App->>DB: Verify participant is Owner or Accepted Responder
    alt Not participant
        App-->>JS: 403 Forbidden
    else Participant verified
        App->>DB: Check idempotency_key -> INSERT messages
        App-->>JS: 201/200 JSON (message id)
        JS->>App: GET /api/threads/<id>/messages?after=lastMessageId
        App->>DB: Mark incoming messages is_read=1, read_at=NOW
        App-->>JS: JSON messages + last_read_id + post_status
    end
```

```mermaid
sequenceDiagram
    autonumber
    participant Tab as Browser Tab (main.js / post_detail.js)
    participant Vis as Page Visibility API
    participant API as Flask Polling APIs

    Note over Tab: Feed updates: 10s | Chat: 3s (15s hidden) | Notifs: 18s
    loop Active Interval
        Tab->>API: GET /api/notifications/summary (18s)
        API-->>Tab: JSON unread count + latest message
        Tab->>API: GET /api/posts/updates?since=... (10s)
        API-->>Tab: JSON new/updated posts count -> sticky pill
    end
    Vis-->>Tab: visibilitychange (hidden -> throttle/pause)
    Vis-->>Tab: visibilitychange (visible -> immediate fetch)
```

```mermaid
flowchart TD
    Admin["Admin views /admin/reports"]
    Ban["POST /admin/user/<id>/ban (CSRF + @admin_required)"]
    Norm["Normalize email (lowercase, Gmail dot/+tag) & phone (last 10 digits)"]
    HMAC["Compute HMAC-SHA256 using SECRET_KEY"]
    StoreBan["INSERT banned_identifiers"]
    UpdateUser["UPDATE users SET is_banned=1, session_version=session_version+1"]
    HidePosts["UPDATE posts SET is_hidden=1 WHERE user_id=?"]
    Audit["INSERT admin_audit_logs ('ban_user')"]
    NextReq["Banned user's next request hits before_request -> session.clear() -> /login"]

    Admin --> Ban --> Norm --> HMAC --> StoreBan --> UpdateUser --> HidePosts --> Audit --> NextReq
```

```mermaid
flowchart TD
    Req["POST /post/<id>/repost"]
    Rate{"@limiter 5/hour OK?"}
    CSRF{"verify_csrf()?"}
    Owner{"Exists, owner matches, not banned?"}
    State{"status=='open' and is_hidden==0?"}
    Cap{"repost_count < 3?"}
    Cool{"last_reposted_at > 24h ago or NULL?"}
    Update["UPDATE created_at, updated_at, last_reposted_at=NOW, repost_count+=1"]

    Req --> Rate
    Rate -->|"No"| E429["429 Too Many Requests"]
    Rate -->|"Yes"| CSRF
    CSRF -->|"No"| E400["400 Invalid Token"]
    CSRF -->|"Yes"| Owner
    Owner -->|"No"| E403["403 / 404"]
    Owner -->|"Yes"| State
    State -->|"No"| E409a["409 Wrong State"]
    State -->|"Yes"| Cap
    Cap -->|"No"| E409b["409 Max 3 Reposts"]
    Cap -->|"Yes"| Cool
    Cool -->|"No"| E409c["409 Cooldown Active"]
    Cool -->|"Yes"| Update
```

```mermaid
sequenceDiagram
    autonumber
    participant Gunicorn as Gunicorn (Procfile: 1 worker, 4 threads)
    participant App as app.py
    participant InitDB as init_db.py
    participant Ext as extensions.py / db_helper.py
    participant Obs as logging_config.py

    Gunicorn->>App: Import app:app
    App->>InitDB: init_db() (CREATE IF NOT EXISTS, ALTER missing cols, backfill banned_identifiers, resync Postgres SERIAL sequences)
    App->>App: Flask(__name__) + SECRET_KEY check (RuntimeError in production if missing)
    App->>Obs: configure_observability(app) (JSON logger + X-Request-ID + optional Sentry)
    App->>App: register_blueprint(health_bp)
    App->>App: Configure Limiter (REDIS_URL / RATELIMIT_STORAGE_URI / memory:// + warning)
    App->>Ext: db = create_db() (Postgres pool or SQLite)
    App-->>Gunicorn: Ready to serve requests
```

---

## 13. Configuration & Environment

### 13.1 Environment Variables
| Variable | Required | Default | Purpose & Where Used |
| :--- | :--- | :--- | :--- |
| `SECRET_KEY` | **Yes in Prod** | Random 32-byte hex (dev) | Session cookie signing + `banned_identifiers` HMAC key (`app.py`, `init_db.py`). Missing in production raises `RuntimeError`. |
| `DATABASE_URL` | Recommended (Prod) | Unset (SQLite fallback) | PostgreSQL connection URL (`postgres://` / `postgresql://` normalized to `postgresql+psycopg://` in `db_helper.py`, `init_db.py`, `migrate_sqlite_to_postgres.py`). |
| `DATABASE_PATH` | Optional (Dev) | `neighborgrid.db` | Local SQLite DB file path (`extensions.py`, `init_db.py`). |
| `FLASK_ENV` / `RENDER` | Optional | Unset | Activates `IS_PRODUCTION = True` (`SESSION_COOKIE_SECURE=True`, HSTS, strict `SECRET_KEY` enforcement in `app.py`). |
| `PORT` | Render auto-sets | `5000` | Gunicorn bind port (`Procfile`: `0.0.0.0:$PORT`). |
| `RATELIMIT_STORAGE_URI` / `REDIS_URL` | Optional | `memory://` | Shared rate-limiter storage backend (`app.py`). |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | Optional | `5` / `10` | SQLAlchemy PostgreSQL engine pool configuration (`db_helper.py`). |
| `SENTRY_DSN` / `SENTRY_TRACES_RATE` | Optional | Unset / `0.1` | Sentry SDK initialization with request-data scrubbing (`logging_config.py`). |
| `LOG_FORMAT` / `LOG_LEVEL` | Optional | `json` / `INFO` | Controls single-line JSON vs plain text logging (`logging_config.py`). |
| `RENDER_GIT_COMMIT` | Render auto-sets | CSS `mtime` | Static asset `?v=` cache-busting query token (`app.py`). |
| `ADMIN_USERNAME` / `ADMIN_EMAIL` / `ADMIN_PASSWORD` | Optional | Unset | Used solely by `seed.py` to create an initial admin user. |

### 13.2 Constants (`config.py` & `helpers.py`)
- `DEFAULT_CITY = "Davangere, Karnataka"`
- `DEFAULT_CENTER = {"lat": 14.4644, "lng": 75.9218, "zoom": 13}`
- `SERVICE_BOUNDS = {"min_lat": 14.35, "max_lat": 14.58, "min_lng": 75.82, "max_lng": 76.02}`
- `DAVANGERE_LOCALITIES`: 10 localities (`Vidyanagar`, `MCC A Block`, `MCC B Block`, `PJ Extension`, `SS Layout`, `KTJ Nagar`, `Jayadeva Circle`, `Anjaneya Badavane`, `Nittuvalli`, `Shamanur Road`).
- `USERNAME_REGEX`: `^[A-Za-z0-9_]{3,20}$` | `EMAIL_REGEX`: `^[^@\s]+@[^@\s]+\.[^@\s]+$` | `RECOVERY_ALPHABET`: `ABCDEFGHJKLMNPQRSTUVWXYZ23456789`.

### 13.3 Local Setup & Run Commands
```bash
git clone https://github.com/Ibtesam1901/CS50-Final-Project.git
cd CS50-Final-Project
python -m venv venv
# Windows PowerShell: venv\Scripts\Activate.ps1  |  macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python init_db.py
python app.py
pytest -v
```

---

## 14. Testing & Quality

- **Automated Test Suite (`pytest -v`):** **32 passed** at commit `63bf21c` (`tests/test_neighborgrid.py` + `test_constraints.py`), verifying:
  - Commercial keyword filter & permissive mutual-aid checks (`test_commercial_filter_*`)
  - Private address regex (`test_private_address_detection`), Davangere bounds (`test_davangere_service_bounds`), out-of-area rejection, Haversine/jitter, `is_safe_url`
  - Registration → `/recovery-codes`, inline duplicate form preservation (`test_register_duplicate_preserves_form_and_shows_inline_error`), case-insensitive username uniqueness, wrong password rejection, legacy `email_verified=0` compatibility, `404` on legacy OTP routes
  - Privacy (`test_second_user_cannot_see_first_users_email_or_phone`), chat participant `403`, owner-only `403`
  - Account lockout after 5 failed logins (`test_account_lockout_after_5_failed_logins`), recovery-code reset & reuse rejection, banned identifier blocking (`test_banned_user_identifiers_blocked_and_unban`), `POST`-only CSRF logout & strict CSP (`test_logout_post_only_with_csrf_and_strict_csp`), repost protections, profile edit & password change (`session_version`), admin audit log, `/health`, `/healthz` (`db_latency_ms`), stale sessions, idempotent `init_db`, custom `403`/`404` pages, landing & `/feed` routes.
- **CI Workflow (`.github/workflows/ci.yml`):** Runs `ruff check .` and `pytest -v` on both SQLite and PostgreSQL 16 service containers on every push/PR to `main`.
- **Manual Browser Verification Checklist (Not Automated in CI):** Confirm at `320px`, `375px`, `768px`, and `1280px` that Leaflet maps load tiles cleanly, browser DevTools console shows zero CSP errors, and the `#mobileLogoutLink` drawer button submits `POST /logout`.

---

## 15. Project History & Decision Log

| Date | Commit(s) | What Changed, Why & Files Affected |
| :--- | :--- | :--- |
| `2026-11-15` | `dc58fba`, `87d6a55` | Initial CS50x NeighborGrid MVP, SQLite schema, test script, README. |
| `2026-11-16` | `b9f46b4`–`07111ef` | Direct messaging, ratings, Leaflet map, Indian categories, Haversine proximity sorting, `Procfile` for Render. |
| `2026-11-20`–`21` | `b08b170`–`b8a0953` | Auto-init SQLite on import, explicit `0.0.0.0:$PORT` Gunicorn bind, live short-polling endpoints & chat sync. |
| `2026-12-06` | `6262a1a`–`d7a8776` | Scoped app to Davangere (`config.py`), added Resend email OTP verification, surfaced Resend HTTP delivery failures. |
| `2026-12-06` | `888bb3f` | **Removed email/OTP verification completely** (deleted `mailer.py`, `verify_email.html`) because email delivery failures blocked real signups; switched to immediate signup/login while keeping legacy `email_verified` column untouched for safety. |
| `2026-12-06` | `153a70a`, `51b1ea4` | Fixed Leaflet loading & dedicated `/map`, private chat contrast, UTC→IST conversion, replaced "Encrypted" badge with truthful "Private", added PostgreSQL persistence (`db_helper.py`), stale-session guard, `/healthz`, removed all Kannada Unicode text (`U+0C80–U+0CFF`) to keep English-only UI. |
| `2026-12-08` | `f8c3d55`, `813b2b4` | Mobile hamburger drawer with reachable Logout, strict 5-color warm editorial palette (`theme.css`), 8-section public landing page (`/`) + `/feed`, fixed Render Postgres `datetime` slicing `500` error in `db_helper.py`. |
| `2026-12-08` | `dff5480`, `234577a` | JSON logging + `X-Request-ID` (`logging_config.py`), `health_bp`, Postgres pooling, CI workflow, OWASP security headers, `admin_audit_logs`, fixed 6 security/CSP loopholes + built `/profile/edit`. |
| `2026-12-09` | `690bb1e`, `9823c45`, `63bf21c` | Preserved registration form fields on inline error, swapped 8 recovery codes to `pbkdf2:sha256:100000`, added mobile `data-disable-on-submit`, synced all Postgres `SERIAL` sequences in `init_db.py`, and added `pkey` auto-heal + real error reporting on `/register`. |

---

## 16. Challenges, Trade-offs & Lessons Learned

- **Email Delivery vs. Frictionless Onboarding:** Relying on third-party email APIs on free hosting blocked signups (`d7a8776` → `888bb3f`). Removing OTP and introducing single-use offline recovery codes (`234577a`) solved lockouts cleanly without email dependencies.
- **CPU Cost of Hashing 8 Recovery Codes (`9823c45`):** Defaulting all 8 codes to `scrypt` made `/register` take ~3.5s locally and 5–12s on Render shared CPU, inducing mobile double-taps. Moving recovery codes to `pbkdf2:sha256:100000` + locking the submit button eliminated accidental duplicate submissions.
- **PostgreSQL Migration Pitfalls (`813b2b4`, `63bf21c`):** SQLite returns timestamps as strings and auto-increments freely; PostgreSQL returns `datetime.datetime` objects (causing Jinja slicing `500`s until normalized in `db_helper.py`) and leaves `SERIAL` sequences stale if rows are imported manually (fixed via `pg_get_serial_sequence` resync in `init_db.py` and `pkey` retry in `/register`).
- **Single Gunicorn Worker vs. Multi-Worker (`Procfile`):** Running `--workers 1 --threads 4` guarantees consistent `Flask-Limiter` `memory://` state when Redis is unset, backed up by SQL `ip_rate_limits` and `users.locked_until`.

---

## 17. Limitations & Future Roadmap

1. **Shared NAT IP Global Rate-Limit Catch:** Currently `default_limits` (`60 per minute` per IP) apply to chat/notification polling endpoints; 3+ active chatters behind one college/mobile CGNAT IP could hit `429`. **Priority Fix:** Key authenticated API limits by `user_id` or upgrade to **Server-Sent Events (SSE)**.
2. **Finish Blueprint Extraction:** Migrate remaining routes out of the ~2,290-line `app.py` into `blueprints/auth.py`, `posts.py`, `matches.py`, `api.py`, and `admin.py`.
3. **Alembic Migrations & Playwright E2E:** Replace manual `init_db.py` schema checks with Alembic and add headless Chromium E2E tests in `.github/workflows/ci.yml`.
4. **PWA & Kannada Localization:** Add `manifest.json`, service worker, Web Push, and optional Kannada (`kn`) translations via `Flask-Babel`.

---

## 18. Appendices

### Appendix A: Full SQL Schema (`schema.sql`)

```sql
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT UNIQUE,
    hash TEXT NOT NULL,
    neighborhood TEXT NOT NULL,
    pincode TEXT,
    phone TEXT,
    bio TEXT,
    latitude REAL,
    longitude REAL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    is_banned INTEGER NOT NULL DEFAULT 0,
    email_verified INTEGER NOT NULL DEFAULT 0,
    failed_login_count INTEGER NOT NULL DEFAULT 0,
    locked_until TIMESTAMP,
    session_version INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    username_changed_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    icon TEXT
);

CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    post_type TEXT NOT NULL CHECK(post_type IN ('request', 'offer')),
    category_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    urgency TEXT NOT NULL DEFAULT 'standard' CHECK(urgency IN ('standard', 'urgent')),
    neighborhood TEXT NOT NULL,
    location_details TEXT,
    latitude REAL,
    longitude REAL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'completed', 'cancelled')),
    is_hidden INTEGER NOT NULL DEFAULT 0,
    is_flagged INTEGER NOT NULL DEFAULT 0,
    last_reposted_at TIMESTAMP,
    repost_count INTEGER NOT NULL DEFAULT 0,
    expires_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY(category_id) REFERENCES categories(id)
);

CREATE INDEX IF NOT EXISTS idx_posts_feed ON posts (neighborhood, status, is_hidden, urgency, created_at);

CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL,
    responder_id INTEGER NOT NULL,
    message TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'declined')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(post_id, responder_id),
    FOREIGN KEY(post_id) REFERENCES posts(id) ON DELETE CASCADE,
    FOREIGN KEY(responder_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL,
    reporter_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(post_id, reporter_id),
    FOREIGN KEY(post_id) REFERENCES posts(id) ON DELETE CASCADE,
    FOREIGN KEY(reporter_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ratings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL,
    rater_id INTEGER NOT NULL,
    recipient_id INTEGER NOT NULL,
    score INTEGER NOT NULL CHECK(score BETWEEN 1 AND 5),
    feedback TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(post_id, rater_id),
    FOREIGN KEY(post_id) REFERENCES posts(id) ON DELETE CASCADE,
    FOREIGN KEY(rater_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY(recipient_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    receiver_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    read_at TIMESTAMP,
    idempotency_key TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(post_id) REFERENCES posts(id) ON DELETE CASCADE,
    FOREIGN KEY(sender_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY(receiver_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS admin_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id INTEGER NOT NULL,
    reason TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(admin_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_audit_admin ON admin_audit_logs(admin_id, created_at);

CREATE TABLE IF NOT EXISTS recovery_codes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    code_hash TEXT NOT NULL,
    used_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_recovery_user ON recovery_codes(user_id, used_at);

CREATE TABLE IF NOT EXISTS banned_identifiers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    identifier_type TEXT NOT NULL,
    identifier_hash TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(identifier_type, identifier_hash),
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ip_rate_limits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ip_address TEXT NOT NULL,
    action TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 1,
    window_start TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(ip_address, action)
);

CREATE TABLE IF NOT EXISTS security_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    event TEXT NOT NULL,
    details TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_security_user ON security_logs(user_id, created_at);
```

### Appendix B: Full Route Summary
All 43 routes (`41` in `app.py` + `2` in `blueprints/health.py`) are listed in Section 9.

### Appendix C: HTTP Security Headers & Exact CSP String
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Strict-Transport-Security: max-age=31536000; includeSubDomains` (HTTPS production)
- `Cache-Control: no-cache, no-store, must-revalidate` (dynamic HTML) / `public, max-age=31536000, immutable` (`?v=` static assets)
- `Content-Security-Policy`: `default-src 'self'; script-src 'self' 'nonce-<per_request>' https://cdn.jsdelivr.net https://unpkg.com; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com https://cdnjs.cloudflare.com https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com data:; img-src 'self' data: https://*.tile.openstreetmap.org https://unpkg.com; connect-src 'self' https://nominatim.openstreetmap.org; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`

### Appendix D: Dependencies (`requirements.txt`)
`flask>=3.0.0`, `cs50>=9.3.0`, `werkzeug>=3.0.0`, `gunicorn>=21.2.0`, `flask-limiter>=3.5.0`, `sqlalchemy>=2.0.0`, `psycopg[binary]>=3.1.0`, `pytest>=8.0.0`.

### Appendix E: Diagram Index (`docs/diagrams/`)
1. `01-system-architecture.mmd` (Section 5.1)
2. `02-layered-components.mmd` (Section 5.2)
3. `03-request-lifecycle.mmd` (Section 5.3)
4. `04-deployment-architecture.mmd` (Section 5.4)
5. `05-er-diagram.mmd` (Section 7.1)
6. `06-post-state-machine.mmd` (Section 8.3)
7. `07-auth-and-registration.mmd` (Section 8.1)
8. `08-password-recovery-sequence.mmd` (Section 12)
9. `09-post-respond-complete-sequence.mmd` (Section 12)
10. `10-messaging-sequence.mmd` (Section 12)
11. `11-live-polling-sequence.mmd` (Section 12)
12. `12-admin-moderation-flow.mmd` (Section 12)
13. `13-repost-flow.mmd` (Section 12)
14. `14-security-layers.mmd` (Section 10.1)
15. `15-ui-navigation-flow.mmd` (Section 11.3)
16. `16-startup-sequence.mmd` (Section 12)

### Appendix F: Open Questions (`NOT CONFIRMED IN CODE`)
1. Active runtime status, Render tier, and live environment variable configuration (`DATABASE_URL`, `REDIS_URL`, `SENTRY_DSN`) on `https://neighbor-grid.onrender.com/` (`NOT CONFIRMED IN CODE` — external to git).
2. Live Chrome DevTools console check for CSP/Leaflet on commits `234577a`–`63bf21c` (`NOT CONFIRMED IN CODE` — Chrome remote debugging was unavailable locally).
