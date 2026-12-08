# NeighborGrid — Complete Technical Documentation

**Last verified against commit:** `234577a` (`2026-12-08`)  
**Project Name:** NeighborGrid (*Mohalla Feed — Davangere Edition*)  
**Version:** `2.0.0` (Security-Hardened Dual-DB Release)  
**Repository:** `https://github.com/Ibtesam1901/CS50-Final-Project`  
**Live URL (from README):** `https://neighbor-grid.onrender.com/` *(Runtime availability NOT CONFIRMED IN CODE)*  
**Author:** Syed Hassan Ibtesam (CS50x Final Project)  
**Document Purpose & Audience:** Authoritative engineering handbook for CS50x reviewers, onboarding developers, security auditors, and non-technical stakeholders.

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

| Field | Value |
| :--- | :--- |
| **System Name** | NeighborGrid (Davangere Mutual-Aid Platform) |
| **Verified Commit** | `234577a` |
| **Primary Stack** | Python 3.12+/3.13, Flask 3.x, Jinja2, SQLite / PostgreSQL (SQLAlchemy + psycopg), Leaflet.js, Bootstrap 5 |
| **Deployment Target** | Render Web Service + Gunicorn (`Procfile`: `--workers 1 --threads 4`) |
| **CI Pipeline** | GitHub Actions (`.github/workflows/ci.yml`: `ruff` + `pytest` on SQLite & PostgreSQL 16) |

---

## 2. Executive Summary

NeighborGrid is a hyperlocal, **strictly non-monetary mutual-aid platform** built for residential neighbourhoods (*mohallas*) in **Davangere, Karnataka**. Instead of commercial classifieds or paid gig marketplaces, neighbours use NeighborGrid to borrow tools, share rides, offer tutoring, coordinate pet care, or request urgent community help without money changing hands.

The system solves three real-world problems simultaneously:
1. **Commercial Spam**: Multi-language regex filtering (`helpers.py`) blocks prices, currency symbols (`₹`, `Rs`, `INR`), and payment apps (`UPI`, `GPay`, `PhonePe`, `Paytm`) before database insertion.
2. **Residential Privacy**: Coordinates displayed on public maps are jittered to ~100m (`jitter_coordinate`), residential house/flat numbers are flagged (`check_private_address`), and email/phone details are never exposed to other users.
3. **Production Reliability & Security**: Dual SQLite/PostgreSQL persistence (`db_helper.py`), idempotent startup migrations (`init_db.py`), strict Content-Security-Policy without `'unsafe-inline'` scripts, CSRF protection on all state-changing routes (including `POST /logout`), single-use recovery codes, account lockouts, and HMAC-hashed banned identifiers.

---

## 3. Project Overview

### 3.1 Vision, Goals & Non-Goals
- **Vision**: Make everyday neighbourhood solidarity safe, local, and effortless without commercial incentives.
- **Goals**:
  - Enable frictionless onboarding (no email/OTP delivery dependency).
  - Enforce Davangere geographic boundaries (`14.35–14.58°N, 75.82–76.02°E`).
  - Provide real-time-feeling updates via lightweight Page-Visibility-aware short polling.
  - Maintain strong OWASP-aligned web security and zero-data-loss deployments.
- **Non-Goals**:
  - Commercial buying, selling, renting, or payment processing.
  - Emergency dispatch replacement (explicitly directs life-threatening emergencies to **112 / 100 / 108**).
  - Client-side end-to-end encrypted (E2EE) messaging (chats are server-stored and access-controlled over HTTPS).

### 3.2 User Roles

| Role | Capabilities | Restrictions |
| :--- | :--- | :--- |
| **Visitor (Logged-out)** | View landing page (`/`), browse public feed (`/feed`), view `/map`, view `/guidelines`, view `/post/<id>` (no chat/actions), view `/profile/<username>`, register/login/reset password. | Cannot create posts, respond, chat, rate, report, or access `/dashboard` or `/profile/edit`. |
| **Registered User** | All visitor capabilities plus `/` renders live feed directly; create/edit/repost/complete/cancel/delete own posts; respond to posts; accept/decline responses on own posts; private 1-to-1 chat on accepted matches; rate completed matches; report posts; manage own `/profile/edit` & recovery codes. | Cannot access `/admin/*`, cannot view other users' email/phone/private chats, limited by route rate limits and 30-day username cooldown. |
| **Admin (`is_admin=1`)** | All registered-user capabilities plus `/admin/reports` moderation queue, dismiss reports, hide/unhide/delete posts, ban/unban users, and issue temporary password resets (`must_change_password=1`), all recorded in `admin_audit_logs`. | Every moderation action is logged with `admin_id`, `action`, `target_type`, `target_id`, and timestamp. |
| **Banned User (`is_banned=1`)** | None. | Blocked at `/login`; active sessions invalidated immediately on next request via `before_request`; email/phone HMAC hashes stored in `banned_identifiers` to block re-registration; posts hidden (`is_hidden=1`). |

### 3.3 Glossary
- **Mohalla**: Neighbourhood / residential locality.
- **Privacy Jitter**: Rounding coordinates to 3 decimal places (`~110m`) via `jitter_coordinate()` so exact home locations cannot be pinpointed on maps.
- **Match**: A neighbour's offer/response to help on a post (`pending` → `accepted` or `declined`).
- **Recovery Code**: A single-use `XXXXX-XXXXX` token stored as a salted hash in `recovery_codes`, allowing password resets without email.
- **Session Version**: Integer counter (`users.session_version`) compared on every request to invalidate old sessions after password changes, resets, or bans.

---

## 4. Technology Stack & Justification

| Technology | Version (`requirements.txt`) | Why Chosen | Where Used |
| :--- | :--- | :--- | :--- |
| **Python** | 3.12+ / 3.13 (`ci.yml` / local) | Rapid development, rich stdlib (`hmac`, `hashlib`, `secrets`, `re`, `math`). | Entire backend (`app.py`, `helpers.py`, `db_helper.py`, `init_db.py`). |
| **Flask** | `>=3.0.0` | Lightweight, explicit routing, Jinja2 integration, easy Blueprint extensibility. | `app.py`, `blueprints/health.py`, `logging_config.py`. |
| **Jinja2** | Bundled with Flask | Server-side rendering with automatic HTML escaping against XSS. | `templates/*.html`. |
| **Werkzeug** | `>=3.0.0` | Industry-standard `scrypt`/`pbkdf2` password & recovery-code hashing (`generate_password_hash`, `check_password_hash`). | `app.py`, `tests/test_neighborgrid.py`. |
| **SQLAlchemy** | `>=2.0.0` | Connection pooling (`pool_pre_ping`, `pool_recycle`) and parameterized Postgres execution. | `db_helper.py`, `init_db.py`. |
| **psycopg[binary]** | `>=3.1.0` | Modern PostgreSQL 3 driver for Render Managed PostgreSQL (`postgresql+psycopg://`). | `db_helper.py`, `init_db.py`. |
| **cs50** | `>=9.3.0` | Listed in `requirements.txt` from initial CS50x origin; actual DB execution uses `db_helper.py` (`SQL` class). | `requirements.txt` (`db_helper.py` replaces `cs50.SQL` at runtime). |
| **SQLite** | Python stdlib `sqlite3` | Zero-config local database for development and isolated `pytest` runs. | `db_helper.py`, `init_db.py`, `schema.sql`. |
| **Flask-Limiter** | `>=3.5.0` | Per-route & global rate limiting with Redis or `memory://` backend. | `app.py`. |
| **Gunicorn** | `>=21.2.0` | Production WSGI HTTP server configured for Render (`--workers 1 --threads 4`). | `Procfile`. |
| **Bootstrap 5 & Font Awesome** | `5.3.3` / `6.5.1` (CDN) | Responsive grid, modals, forms, and icons overridden by `theme.css` tokens. | `templates/layout.html`, `static/css/theme.css`. |
| **Leaflet.js & OpenStreetMap** | `1.9.4` (CDN + OSM tiles) | Open-source interactive maps with zero API key billing required. | `templates/map.html`, `templates/index.html`, `templates/post_detail.html`, `static/js/*.js`. |
| **pytest** | `>=8.0.0` | Automated unit and integration testing across 31 test cases. | `tests/test_neighborgrid.py`, `test_constraints.py`, `pyproject.toml`. |

---

## 5. System Architecture

### 5.1 High-Level System Architecture
**Title:** NeighborGrid System Architecture  
**Caption:** End-to-end topology connecting browser clients, Render/Gunicorn, Flask, dual SQLite/PostgreSQL storage, and external CDNs/OSM.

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

*Explanation:* Clients receive server-rendered HTML and JSON polling responses over HTTPS from Render. Static vendor assets (Bootstrap, Font Awesome, Leaflet, Google Fonts) and OpenStreetMap tiles are loaded directly by the browser under strict CSP allowlists. On the server, Gunicorn runs a single multi-threaded worker process so in-memory rate limits stay consistent when Redis is not configured, while `db_helper.py` routes queries to PostgreSQL in production or SQLite locally.

### 5.2 Layered Component Architecture
**Title:** Layered Application Architecture  
**Caption:** Separation of presentation templates/assets, routing/observability, domain validators, and data access.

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

*Explanation:* Presentation is strictly decoupled from executable inline JS (`static/js/*.js` reads `<script type="application/json">` configs and `meta[name="csrf-token"]`). `app.py` and `blueprints/health.py` share `extensions.db` to prevent circular imports, while domain rules (Hinglish commercial filter, residential address guard, HMAC identifier normalization, Davangere bounding box) live in `helpers.py` and `config.py`.

### 5.3 Request Lifecycle
**Title:** HTTP Request-to-Response Lifecycle  
**Caption:** Every hook executed from ingress to response header attachment.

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

*Explanation:* `logging_config.py` assigns a 12-character `g.request_id` and records `duration_ms`. `ensure_csrf_token_and_valid_session()` generates a fresh `g.csp_nonce`, verifies `is_banned`, `session_version`, and `must_change_password`, and clears stale sessions. `after_request` attaches `Cache-Control: no-store` on dynamic pages (and `max-age=31536000, immutable` on versioned `?v=` static files) plus OWASP security headers.

### 5.4 Deployment Architecture
**Title:** GitHub-to-Render Deployment Pipeline  
**Caption:** CI validation and Render cloud deployment flow.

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

*Explanation:* `Procfile` runs `gunicorn --workers 1 --threads 4 --timeout 60 --graceful-timeout 30 --bind 0.0.0.0:$PORT app:app`. When `DATABASE_URL` is configured on Render, data persists in Render Managed PostgreSQL across deploys; otherwise `neighborgrid.db` sits on Render's ephemeral disk and resets on every deploy. Render Free Tier services sleep after inactivity, causing a cold-start delay until `/health` or `/healthz` warms them.

---

## 6. Project Structure

```text
CS50-Final-Project/
├── .env.example                   # Sample environment variables (SECRET_KEY, PORT, DATABASE_PATH, FLASK_ENV)
├── .github/workflows/ci.yml       # GitHub Actions CI: ruff lint + pytest on SQLite and PostgreSQL 16
├── .gitignore                     # Excludes venv, __pycache__, *.db, .env, .pytest_cache
├── DEPLOY.md                      # Render deployment & Postgres setup guide
├── Procfile                       # Gunicorn startup command (1 worker, 4 threads, 60s timeout)
├── README.md                      # Project overview, setup instructions, and documentation link
├── app.py                         # Core Flask app, config, CSP/security headers, SSR & JSON routes
├── config.py                      # Davangere DEFAULT_CENTER, SERVICE_BOUNDS, DAVANGERE_LOCALITIES
├── db_helper.py                   # Dual-dialect SQL wrapper (PostgreSQL via SQLAlchemy+psycopg / SQLite)
├── extensions.py                  # Shared db instance factory preventing blueprint circular imports
├── helpers.py                     # Filters (commercial, private address), jitter, HMAC, recovery codes, decorators
├── init_db.py                     # Idempotent schema creation, column migrations, indexes, ban backfill
├── logging_config.py              # Structured JSON request logging, X-Request-ID, optional Sentry SDK
├── migrate_sqlite_to_postgres.py  # Non-destructive, idempotent data migration script (SQLite -> Postgres)
├── pyproject.toml                 # pytest pythonpath/testpaths and ruff linter settings
├── requirements.txt               # Python dependency specifications
├── schema.sql                     # Reference SQLite DDL schema and initial category seed data
├── seed.py                        # Optional demo seed script
├── test_constraints.py            # Constraint verification test
├── test_suite.py                  # Legacy/supplementary test script
├── blueprints/
│   ├── __init__.py                # Blueprints package marker
│   └── health.py                  # /health and /healthz (with db_latency_ms) endpoints
├── docs/
│   ├── TECHNICAL_DOCUMENTATION.md # This engineering handbook
│   └── diagrams/*.mmd             # 16 standalone Mermaid diagram source files
├── static/
│   ├── css/theme.css              # Strict 5-color design tokens, Bootstrap/Leaflet overrides, responsive rules
│   ├── og-image.png               # 1200x630 Open Graph / Twitter social preview image
│   └── js/
│       ├── main.js                # Global polling, relative time, toast alerts, mobile drawer, location modal, data-confirm
│       ├── feed.js                # Feed/Map toggle, Leaflet feed pins, live GPS recenter
│       ├── map_page.js            # Dedicated /map Leaflet view, category/urgency filters, fit-bounds
│       ├── post_detail.js         # 3s/15s chat polling, optimistic send, idempotency, post detail Leaflet map
│       ├── post_form.js           # Character counter, emergency notice toggle, GPS coordinate helper
│       ├── profile_edit.js        # Dirty-state Save/Discard, sensitive password prompt toggle, validation
│       └── recovery_codes.js      # Copy codes, Download .txt, required checkbox gate
├── templates/
│   ├── layout.html                # Base layout, sticky navbar, mobile drawer, POST logout forms, flash/banners, footer
│   ├── partials/logo.html         # Brand SVG diamond logo partial
│   ├── landing.html               # 8-section public landing page for logged-out visitors on /
│   ├── index.html                 # Interactive Mohalla Feed + collapsible map view
│   ├── map.html                   # Dedicated full-height Davangere map page
│   ├── post_detail.html           # Post view, owner lifecycle/repost bar, offers, private chat, ratings, report modal
│   ├── new_post.html              # Create post form with commercial & landmark privacy hints
│   ├── edit_post.html             # Edit open post form
│   ├── dashboard.html             # Personal dashboard (my posts, incoming offers, sent offers)
│   ├── profile.html               # Public neighbour profile (username, area, helped count, ratings only)
│   ├── profile_edit.html          # Account settings, password change, recovery codes, security logs, activity
│   ├── recovery_codes.html        # One-time 8 recovery codes display with Copy & Download .txt
│   ├── forgot_password.html       # Recovery-code password reset form
│   ├── login.html                 # Login form with ?next= support and Forgot password link
│   ├── register.html              # Registration form with Davangere locality & optional GPS coordinates
│   ├── guidelines.html            # Community safety guidelines & emergency numbers
│   ├── admin_reports.html         # Moderator queue for reports, hide/unhide/delete, ban/unban
│   ├── apology.html               # Structured error/validation message template
│   ├── 403.html                   # Styled 403 Forbidden page
│   ├── 404.html                   # Styled 404 Not Found page
│   ├── 429.html                   # Styled 429 Too Many Requests page
│   └── 500.html                   # Styled 500 Internal Server Error page
└── tests/
    └── test_neighborgrid.py       # 30 pytest unit/integration tests (plus 1 in test_constraints.py = 31 total)
```

---

## 7. Database Design

### 7.1 Entity-Relationship Diagram
**Title:** NeighborGrid Database ER Diagram  
**Caption:** All 12 relational tables, primary/foreign keys, and cardinalities.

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

### 7.2 Data Dictionary (Summary of All 12 Tables)

| Table | Purpose | Key Columns & Constraints | Indexes |
| :--- | :--- | :--- | :--- |
| `users` | Resident accounts, auth, lockout & session state | `id` PK, `username` UNIQUE, `email` UNIQUE, `hash`, `neighborhood`, `pincode`, `phone`, `bio`, `latitude`, `longitude`, `is_admin` (0), `is_banned` (0), `failed_login_count` (0), `locked_until`, `session_version` (1), `must_change_password` (0), `username_changed_at`, `created_at` | `UNIQUE(username)`, `UNIQUE(email)` |
| `categories` | Mutual-aid categories (8 seeded Indian categories) | `id` PK, `name` UNIQUE, `description`, `icon` | `UNIQUE(name)` |
| `posts` | Community requests and offers | `id` PK, `user_id` FK→`users`, `post_type` (`request`/`offer`), `category_id` FK→`categories`, `title`, `description`, `urgency` (`standard`/`urgent`), `neighborhood`, `location_details`, `latitude`, `longitude`, `status` (`open`/`in_progress`/`completed`/`cancelled`), `is_hidden`, `is_flagged`, `last_reposted_at`, `repost_count` (0), `expires_at`, `created_at`, `updated_at`, `completed_at` | `idx_posts_feed`, `idx_posts_status`, `idx_posts_category`, `idx_posts_created`, `idx_posts_updated`, `idx_posts_user` |
| `matches` | Neighbour responses to posts | `id` PK, `post_id` FK→`posts`, `responder_id` FK→`users`, `message`, `status` (`pending`/`accepted`/`declined`), `created_at`, `UNIQUE(post_id, responder_id)` | `idx_matches_post`, `idx_matches_responder` |
| `reports` | User-submitted moderation reports | `id` PK, `post_id` FK→`posts`, `reporter_id` FK→`users`, `reason`, `created_at`, `UNIQUE(post_id, reporter_id)` | `UNIQUE(post_id, reporter_id)` |
| `ratings` | Post-completion 1–5 star reviews | `id` PK, `post_id` FK→`posts`, `rater_id` FK→`users`, `recipient_id` FK→`users`, `score` (`1..5`), `feedback`, `created_at`, `UNIQUE(post_id, rater_id)` | `UNIQUE(post_id, rater_id)` |
| `messages` | Private 1-to-1 thread messages | `id` PK, `post_id` FK→`posts`, `sender_id` FK→`users`, `receiver_id` FK→`users`, `content`, `is_read` (0), `read_at`, `idempotency_key`, `created_at` | `idx_messages_post`, `idx_messages_thread`, `idx_messages_receiver` |
| `recovery_codes` | Hashed single-use password reset codes | `id` PK, `user_id` FK→`users`, `code_hash`, `used_at`, `created_at` | `idx_recovery_user` |
| `banned_identifiers` | Keyed HMAC-SHA256 hashes of banned emails/phones | `id` PK, `user_id` FK→`users`, `identifier_type` (`email`/`phone`), `identifier_hash`, `created_at`, `UNIQUE(identifier_type, identifier_hash)` | `UNIQUE(identifier_type, identifier_hash)` |
| `ip_rate_limits` | Persistent per-IP failure tracking | `id` PK, `ip_address`, `action`, `attempts` (1), `window_start`, `UNIQUE(ip_address, action)` | `UNIQUE(ip_address, action)` |
| `security_logs` | User security audit trail | `id` PK, `user_id` FK→`users`, `event`, `details`, `created_at` | `idx_security_user` |
| `admin_audit_logs` | Moderator action audit trail | `id` PK, `admin_id` FK→`users`, `action`, `target_type`, `target_id`, `reason`, `created_at` | `idx_audit_admin` |

### 7.3 Migration Approach & Privacy Design
- **Idempotent Startup Migrations (`init_db.py`)**: Runs automatically on app import (`app.py`). Uses `CREATE TABLE IF NOT EXISTS` and `ALTER TABLE ... ADD COLUMN` guarded by `PRAGMA table_info` (SQLite) or `ADD COLUMN IF NOT EXISTS` (PostgreSQL). Never drops or wipes user data. Drops legacy `email_otps` table if present and backfills `banned_identifiers` for any `is_banned = 1` users.
- **Privacy Design**: Other users see **only** `username`, general `neighborhood`, public posts, and completed/rating counts. `email`, `phone`, `hash`, recovery codes, and exact coordinates are never returned on `/profile/<username>`, `/api/posts`, or `/post/<id>`.

---

## 8. Feature-by-Feature Documentation

1. **Registration, Login & Sessions**:
   - *WHAT/WHY/HOW*: `/register` validates username (`^[A-Za-z0-9_]{3,20}$`), email (`EMAIL_REGEX`), password strength (`validate_password_strength`: >=8 chars, >=1 letter, >=1 digit), Davangere bounds (`is_within_service_area`), banned/duplicate normalized identifiers, hashes password with Werkzeug, stores 8 hashed recovery codes, logs in immediately with `session.permanent = True` (7 days), and redirects to `/recovery-codes`. `/login` checks `ip_rate_limits` and `users.locked_until` (5 failures → 15-min lock). `/logout` is `POST`-only with `verify_csrf()`.
2. **Requests & Offers Creation/Editing (`/post/new`, `/post/<id>/edit`)**:
   - *WHAT/WHY/HOW*: Supports `request` and `offer`, 8 categories, `standard`/`urgent` urgency, commercial content filter (`check_commercial_content`), private residential address check (`check_private_address`), and Davangere bounding box check.
3. **Post Lifecycle State Machine**:
   - **Title:** Post Lifecycle State Diagram  
   - **Caption:** Allowed transitions between `open`, `in_progress`, `completed`, and `cancelled`.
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
   ```
4. **Feed, Search & Live Filtering (`/`, `/feed`, `/api/posts`)**:
   - *WHAT/WHY/HOW*: Logged-out `/` renders the 8-section `landing.html`; logged-in `/` and `/feed` render `_render_feed()` with type/category/urgency/locality/radius/search filters and `haversine_km` distance sorting.
5. **Live Polling Updates (`/api/posts/updates`, `/api/notifications/summary`, `/api/threads/<id>/messages`)**:
   - *WHAT/WHY/HOW*: Chosen over WebSockets for Render free-tier Gunicorn compatibility. `main.js` polls feed updates every 10s and notification summaries every 18s; `post_detail.js` polls thread messages every 3s (15s when tab is hidden via Page Visibility API).
6. **Post Detail, Responding, Completion & Ratings (`/post/<id>`, `/post/<id>/respond`, `/match/<id>/accept|decline`, `/post/<id>/complete`, `/post/<id>/rate`)**:
   - *WHAT/WHY/HOW*: Owners accept one match (auto-declining others and moving post to `in_progress`), unlock private chat, complete the post, and submit 1–5 star ratings (`UNIQUE(post_id, rater_id)`).
7. **Direct Messaging (`/post/<id>/messages`, `/api/threads/<id>/messages`)**:
   - *WHAT/WHY/HOW*: Strictly restricted (`403`) to post owner and accepted responder; uses `idempotency_key` to prevent duplicate sends and updates `is_read` / `read_at` on fetch.
8. **Personal Dashboard (`/dashboard`)**:
   - *WHAT/WHY/HOW*: Displays user's created posts, incoming pending responses, and offers made to other neighbours.
9. **Neighbourhood Map (`/map`, `map_page.js`, `feed.js`)**:
   - *WHAT/WHY/HOW*: Leaflet 1.9.4 + OpenStreetMap tiles centered on Davangere (`14.4644, 75.9218`), displaying jittered coordinates with category/urgency filters and tile-error fallback.
10. **Repost Cooldown & Caps (`POST /post/<id>/repost`)**:
    - *WHAT/WHY/HOW*: Enforces owner (`403`), `status == 'open'` & `is_hidden == 0` (`409`), `repost_count < 3` (`409`), 24-hour cooldown via `last_reposted_at` (`409`), and `@limiter.limit("5 per hour")` (`429`).
11. **Profile & Profile Editing (`/profile`, `/profile/edit`, `/profile/password`, `/profile/recovery-codes`, `/profile/<username>`)**:
    - *WHAT/WHY/HOW*: Public `/profile/<username>` hides all PII. Authenticated `/profile/edit` lets users update locality, username (once per 30 days), email/phone (requires current password + banned/duplicate check), change password (bumps `session_version` while keeping current session signed in), regenerate recovery codes, and inspect `security_logs`.
12. **Password Recovery & Admin Reset (`/recovery-codes`, `/forgot-password`, `/admin/user/<id>/reset-password`)**:
    - *WHAT/WHY/HOW*: 8 single-use `XXXXX-XXXXX` codes hashed at signup; `/forgot-password` validates code, marks `used_at`, resets password, bumps `session_version`, and logs to `security_logs`. Admin reset sets a temporary password with `must_change_password=1`.
13. **Admin Moderation (`/admin/reports`, `dismiss`, `hide`, `unhide`, `delete`, `ban`, `unban`, `reset-password`)**:
    - *WHAT/WHY/HOW*: `@admin_required` routes record every action in `admin_audit_logs`; banning stores HMAC-SHA256 hashes of normalized email/phone in `banned_identifiers`, hides posts, and bumps `session_version`.
14. **Landing, Safety Guidelines, Health & Error Pages (`/`, `/guidelines`, `/health`, `/healthz`, `403`, `404`, `429`, `500`, `apology.html`)**:
    - *WHAT/WHY/HOW*: Full coverage of static/editorial pages, India emergency numbers (`112`/`100`/`108`), DB latency health probe, and styled 5-color error pages.

---

## 9. Complete Route Reference

| Method(s) | Route | Auth | Role | CSRF | Rate Limit | Response |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | No | Any | No | Global | JSON `{"status":"healthy"}` |
| `GET` | `/healthz` | No | Any | No | Global | JSON `{"status":"ok","db":"connected","db_latency_ms":...}` |
| `GET` | `/` | No | Any | No | Global | `landing.html` (anon) or `index.html` (auth) |
| `GET` | `/feed` | No | Any | No | Global | `index.html` |
| `GET` | `/map` | No | Any | No | Global | `map.html` |
| `POST` | `/api/user/location` | No | Any | Yes | Global | JSON coords/locality |
| `GET` | `/api/posts` | No | Any | No | Global | JSON jittered posts |
| `GET` | `/api/posts/updates` | No | Any | No | `60/min` | JSON update counts |
| `GET` | `/api/notifications/summary` | No | Any | No | `60/min` | JSON unread counts |
| `GET` | `/api/threads/<int:post_id>/messages` | Yes | Participant | No | `60/min` | JSON messages |
| `GET, POST` | `/register` | No | Any | Yes (POST) | `10/min` + IP | `register.html` / `/recovery-codes` |
| `GET, POST` | `/recovery-codes` | Yes | Owner | Yes (POST) | Global | `recovery_codes.html` / `/` |
| `GET, POST` | `/forgot-password` | No | Any | Yes (POST) | `5/hr` + IP | `forgot_password.html` / `/login` |
| `GET, POST` | `/login` | No | Any | Yes (POST) | `10/min` + IP | `login.html` / redirect |
| `POST` | `/logout` | No | Any | Yes | Global | Redirect `/` |
| `GET` | `/guidelines` | No | Any | No | Global | `guidelines.html` |
| `GET, POST` | `/post/new` | Yes | User | Yes (POST) | `20/min` | `new_post.html` / `/post/<id>` |
| `GET` | `/post/<int:post_id>` | No | Any | No | Global | `post_detail.html` |
| `POST` | `/post/<int:post_id>/messages` | Yes | Participant | Yes | `30/min` | JSON / redirect |
| `POST` | `/post/<int:post_id>/rate` | Yes | Participant | Yes | Global | Redirect `/post/<id>` |
| `POST` | `/post/<int:post_id>/respond` | Yes | Non-owner | Yes | `15/min` | Redirect `/post/<id>` |
| `POST` | `/match/<int:match_id>/accept` | Yes | Owner | Yes | Global | Redirect `/post/<id>` |
| `POST` | `/match/<int:match_id>/decline` | Yes | Owner | Yes | Global | Redirect `/post/<id>` |
| `POST` | `/post/<int:post_id>/complete` | Yes | Owner | Yes | Global | Redirect `/post/<id>` |
| `POST` | `/post/<int:post_id>/cancel` | Yes | Owner | Yes | Global | Redirect `/post/<id>` |
| `POST` | `/post/<int:post_id>/delete` | Yes | Owner/Admin | Yes | Global | Redirect `/dashboard` |
| `POST` | `/post/<int:post_id>/repost` | Yes | Owner | Yes | `5/hr` | Redirect `/post/<id>` |
| `GET, POST` | `/post/<int:post_id>/edit` | Yes | Owner | Yes (POST) | Global | `edit_post.html` / `/post/<id>` |
| `GET` | `/dashboard` | Yes | User | No | Global | `dashboard.html` |
| `GET` | `/profile` | Yes | User | No | Global | Redirect `/profile/edit` |
| `GET, POST` | `/profile/edit` | Yes | Owner | Yes (POST) | `20/hr` | `profile_edit.html` |
| `POST` | `/profile/password` | Yes | Owner | Yes | `10/hr` | Redirect `/profile/edit` |
| `POST` | `/profile/recovery-codes` | Yes | Owner | Yes | `5/hr` | Redirect `/recovery-codes` |
| `GET` | `/profile/<username>` | No | Any | No | Global | `profile.html` |
| `POST` | `/post/<int:post_id>/report` | Yes | User | Yes | `5/min` | Redirect `/post/<id>` |
| `GET` | `/admin/reports` | Yes | Admin | No | Global | `admin_reports.html` |
| `POST` | `/admin/report/<int:report_id>/dismiss` | Yes | Admin | Yes | Global | Redirect `/admin/reports` |
| `POST` | `/admin/post/<int:post_id>/hide` | Yes | Admin | Yes | Global | Redirect `/admin/reports` |
| `POST` | `/admin/post/<int:post_id>/unhide` | Yes | Admin | Yes | Global | Redirect `/admin/reports` |
| `POST` | `/admin/post/<int:post_id>/delete` | Yes | Admin | Yes | Global | Redirect `/admin/reports` |
| `POST` | `/admin/user/<int:user_id>/ban` | Yes | Admin | Yes | Global | Redirect `/admin/reports` |
| `POST` | `/admin/user/<int:user_id>/unban` | Yes | Admin | Yes | Global | Redirect `/admin/reports` |
| `POST` | `/admin/user/<int:user_id>/reset-password` | Yes | Admin | Yes | Global | Redirect `/admin/reports` |

---

## 10. Security Architecture

### 10.1 Defense-in-Depth Layers
**Title:** NeighborGrid 5-Layer Security Architecture  
**Caption:** Stacked controls protecting transport, sessions, endpoints, business logic, and stored data.

```mermaid
flowchart LR
    L1["1. Transport & Headers (HTTPS, HSTS, strict CSP + nonce, X-Frame-Options: DENY)"]
    L2["2. Rate Limiting & Lockout (Flask-Limiter, ip_rate_limits, 5-fail/15m lockout)"]
    L3["3. Session & CSRF (HttpOnly/SameSite=Lax/Secure, session_version, verify_csrf)"]
    L4["4. Authorization & Privacy (@login_required, @admin_required, 403 checks, ~100m jitter)"]
    L5["5. Data & Content Safety (Parameterized SQL, Commercial/PII filters, HMAC banned_identifiers)"]

    L1 --> L2 --> L3 --> L4 --> L5
```

### 10.2 Security Review Remediation Status

| Issue Identified | Status | Implementation Summary |
| :--- | :--- | :--- |
| Repost abuse & status bypass | **FIXED** | Enforces owner (`403`), `open` & visible (`409`), 24h cooldown (`last_reposted_at`), max 3 reposts (`repost_count`), and `5/hr` limit (`429`). |
| Multi-worker rate-limit bypass | **FIXED** | `Procfile` uses `--workers 1 --threads 4`; supports `REDIS_URL`/`RATELIMIT_STORAGE_URI`; DB-backed `failed_login_count`/`locked_until` + `ip_rate_limits` survive restarts. |
| Missing account recovery | **FIXED** | 8 single-use hashed recovery codes at signup + `/forgot-password` + existing-user banner + `/profile/edit#security` + admin temp-password reset. |
| Banned users re-registering | **FIXED** *(with inherent email/phone limitation)* | `banned_identifiers` stores HMAC-SHA256 hashes of normalized email (lowercase + Gmail dot/`+tag` strip) & phone (last 10 digits); blocked on `/register` & `/profile/edit`. |
| Logout via GET without CSRF | **FIXED** | `/logout` is `POST`-only with `verify_csrf()`; all UI logout controls use POST forms. |
| CSP `'unsafe-inline'` scripts | **FIXED** | Removed `'unsafe-inline'` from `script-src`; uses per-request `csp_nonce`, `object-src 'none'`, `frame-ancestors 'none'`, and external `static/js/*.js`. |

---

## 11. Frontend & UI/UX Design System

### 11.1 Strict 5-Color Palette & Tokens (`static/css/theme.css`)
NeighborGrid enforces a warm editorial 5-color palette with **zero pure white (`#fff`) or pure black (`#000`)**.

| Token | Hex / Value | Role |
| :--- | :--- | :--- |
| `--cambridge-blue` | `#A1B5A8` | Offer badges, success states, calm accent pills (`-100`, `-300` alpha tints) |
| `--khaki` | `#CBB093` | Borders, dividers, secondary surfaces (`-200`, `-400` alpha tints) |
| `--fawn` | `#DFA477` | Active navbar highlight, warnings, urgency accents (`-300` alpha tint) |
| `--redwood` | `#A4624D` | Request accents, derived `--redwood-600` (`#8D4F3D`), `--redwood-700` (`#7A3F30` primary CTA), `--redwood-800` (`#592D22`), `--redwood-900` (`#3A1F17` navbar & primary ink) |
| `--almond` | `#F5DFC5` | Page background, derived `--almond-50` (`#FBF1E4` cards), `--almond-100` (`#F8E8D4` subtle fills) |

> **Leftover Palette Audit:** No active templates reference the legacy `--color-dark-green` / `--color-moss-green` / `--color-beige` / `--color-rosy-brown` tokens; all were migrated in commit `813b2b4`.

### 11.2 Typography, Spacing, Layout & Components
- **Fonts**: `Fraunces` (`--font-display`) for headings/brand, `DM Sans` (`--font-sans`) for body/UI.
- **Spacing & Radii**: 4/8px scale (`--space-1: 4px` to `--space-8: 64px`), radii (`6px`, `10px`, `14px`), Redwood-900 warm shadows (`--shadow-sm/md/lg`).
- **Accessibility & Responsive Rules**: Sticky Redwood-900 navbar, slide-in `#mobileDrawer` (below `992px`), `>= 44x44px` tap targets, `16px` mobile inputs to prevent iOS zoom, `100dvh`, `env(safe-area-inset-*)`, skip-to-content link, and `@media (prefers-reduced-motion: reduce)`.
- **Component Inventory**: `.btn-primary/secondary/outline-primary`, `.card`, `.ng-badge`, `.badge-request/offer`, `.ng-feature-card`, `.ng-step-num`, `.ng-logout-btn`, `.mobile-drawer`, Bootstrap modals (`locationPromptModal`, report modal), flash alerts, and error pages (`403`, `404`, `429`, `500`, `apology`).

### 11.3 UI Navigation Flow
**Title:** User Interface Navigation Flow  
**Caption:** Page-to-page navigation paths for visitors, logged-in residents, and admins.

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

### 12.1 Registration & First Login
**Title:** New User Registration Flow  
**Caption:** Validation, identifier screening, recovery-code generation, and one-time confirmation gate.

```mermaid
flowchart TD
    Start(["Visitor opens /register"])
    Submit["POST /register (CSRF + IP limit check)"]
    ValFields{"Valid username, email, strong password, Davangere bounds?"}
    ValBan{"Banned or duplicate normalized email/phone?"}
    CreateUser["INSERT users + 8 hashed recovery_codes + security_logs"]
    ShowCodes["Redirect /recovery-codes (one-time Copy / Download .txt)"]
    ConfirmCodes["POST /recovery-codes (checkbox saved_confirmed=on)"]
    HomeFeed["Authenticated Feed (/)"]

    Start --> Submit --> ValFields
    ValFields -->|"No"| Err400["400 Apology"]
    ValFields -->|"Yes"| ValBan
    ValBan -->|"Yes"| Err403["403 / 400 Rejected"]
    ValBan -->|"No"| CreateUser --> ShowCodes --> ConfirmCodes --> HomeFeed
```

### 12.2 Password Recovery Sequence
**Title:** Recovery-Code Password Reset Sequence  
**Caption:** Single-use code verification, lockout enforcement, and global `session_version` invalidation.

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

### 12.3 Post Creation, Matching & Completion
**Title:** Mutual-Aid Post & Match Sequence  
**Caption:** Full lifecycle from post creation through helper matching, completion, and rating.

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

### 12.4 Direct Messaging & Live Polling
**Title:** Private Thread Messaging Sequence  
**Caption:** Idempotent message submission and participant-scoped polling.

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

**Title:** Background Live Polling Sequence  
**Caption:** Visibility-aware short polling for feed updates and notification counts.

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

### 12.5 Admin Ban, Repost & Startup Flows
**Title:** Admin Ban & Identifier Hashing Flow  
**Caption:** Normalizing and HMAC-hashing identifiers while invalidating active sessions.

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

**Title:** Repost Validation & Cooldown Flow  
**Caption:** Multi-gate enforcement for `POST /post/<id>/repost`.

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

**Title:** Application Startup Sequence  
**Caption:** Initialization order from Gunicorn worker boot to route readiness.

```mermaid
sequenceDiagram
    autonumber
    participant Gunicorn as Gunicorn (Procfile)
    participant App as app.py
    participant InitDB as init_db.py
    participant Ext as extensions.py / db_helper.py
    participant Obs as logging_config.py

    Gunicorn->>App: Import app:app
    App->>InitDB: init_db() (CREATE IF NOT EXISTS, ALTER missing cols, backfill banned_identifiers)
    App->>App: Flask(__name__) + SECRET_KEY check (fail-fast in prod)
    App->>Obs: configure_observability(app) (JSON logger + optional Sentry)
    App->>App: register_blueprint(health_bp)
    App->>App: Configure Limiter (REDIS_URL / RATELIMIT_STORAGE_URI / memory://)
    App->>Ext: db = create_db() (Postgres pool or SQLite)
    App-->>Gunicorn: Ready to serve requests
```

---

## 13. Configuration & Environment

| Variable | Required? | Default | Purpose & Where Used |
| :--- | :--- | :--- | :--- |
| `SECRET_KEY` | **Yes in Prod** | Random 32-byte hex (dev) | Session signing + `banned_identifiers` HMAC key (`app.py`, `init_db.py`). Raises `RuntimeError` if missing in production. |
| `DATABASE_URL` | Recommended (Prod) | Unset (SQLite fallback) | PostgreSQL URL (`postgres://` normalized to `postgresql+psycopg://` in `db_helper.py`, `init_db.py`). |
| `DATABASE_PATH` | Optional (Dev) | `neighborgrid.db` | Local SQLite file path (`extensions.py`, `init_db.py`). |
| `FLASK_ENV` / `RENDER` | Optional | Unset | Enables `IS_PRODUCTION` mode (`SESSION_COOKIE_SECURE=True`, HSTS, strict `SECRET_KEY` check in `app.py`). |
| `PORT` | Render sets it | `5000` | Gunicorn bind port (`Procfile`). |
| `RATELIMIT_STORAGE_URI` / `REDIS_URL` | Optional | `memory://` | Shared rate-limiter backend (`app.py`). |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | Optional | `5` / `10` | SQLAlchemy Postgres pool limits (`db_helper.py`). |
| `SENTRY_DSN` / `SENTRY_TRACES_RATE` | Optional | Unset / `0.1` | Sentry error tracking (`logging_config.py`). |
| `LOG_FORMAT` / `LOG_LEVEL` | Optional | `json` / `INFO` | Structured logging format & verbosity (`logging_config.py`). |
| `RENDER_GIT_COMMIT` | Render sets it | CSS `mtime` | Static asset `?v=` cache-busting (`app.py`). |

### Running Locally From Scratch
```bash
git clone https://github.com/Ibtesam1901/CS50-Final-Project.git
cd CS50-Final-Project
python -m venv venv
# Windows: venv\Scripts\activate  |  macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python init_db.py
python app.py
pytest -v
```

---

## 14. Testing & Quality

- **Automated Suite**: `pytest -v` runs **31 tests** across `tests/test_neighborgrid.py` and `test_constraints.py` (all 31 passing at commit `234577a`), covering:
  - Commercial/anti-selling & private-address filters
  - Davangere bounding box, Haversine distance, coordinate jitter, safe URL redirects
  - Registration → `/recovery-codes`, immediate login, `404` on legacy OTP routes, `200` on `/forgot-password`
  - Account lockout after 5 failed logins, recovery-code reset & reuse rejection
  - Banned-user Gmail/phone normalization blocking
  - `POST`-only CSRF `/logout`, strict CSP header (`object-src 'none'`, no `'unsafe-inline'` in `script-src`)
  - Repost protections (`403` / `409`), profile edit + password change (`session_version`), admin audit logs, `/health`, `/healthz` (`db_latency_ms`), custom `403`/`404` pages, landing & `/feed` routes.
- **CI Pipeline**: `.github/workflows/ci.yml` executes `ruff check .` and `pytest -v` against both SQLite and a `postgres:16` service container.

---

## 15. Project History & Decision Log

| Date | Commit | Summary & Rationale |
| :--- | :--- | :--- |
| `2026-11-15` | `dc58fba`, `87d6a55` | Initial CS50x NeighborGrid MVP, tests, seed data, README. |
| `2026-11-16` | `b9f46b4`, `065b10d`, `3800ef8`, `07111ef` | Added ratings, direct chat, Leaflet map, Indian categories, Haversine sorting, and `Procfile` for Render. |
| `2026-11-20`–`21` | `b08b170`, `1766e97`, `c73515e`, `b8a0953` | Auto-init SQLite on startup, explicit Gunicorn port bind, live polling updates & chat sync. |
| `2026-12-06` | `6262a1a` → `d7a8776` | Localized to Davangere, added Resend email/OTP verification, surfaced delivery failures. |
| `2026-12-06` | `888bb3f` | **Removed email/OTP verification completely** because Render free-tier email delivery failures blocked user signups; enabled immediate signup/login. |
| `2026-12-06` | `153a70a`, `51b1ea4` | Fixed Leaflet map rendering, added `/map`, Postgres persistence (`db_helper.py`), stale-session guard, `/healthz`, removed non-English/Kannada UI text for English consistency. |
| `2026-12-08` | `f8c3d55`, `813b2b4` | Mobile drawer with reachable Logout, strict 5-color Almond/Redwood/Cambridge Blue/Khaki/Fawn design system, 8-section landing page, and Postgres `datetime` 500 fix. |
| `2026-12-08` | `dff5480`, `234577a` | Added JSON logging, `X-Request-ID`, `admin_audit_logs`, DB pooling, `health_bp`, CI workflow, and fixed all 6 security/CSP loopholes + `/profile/edit`. |

---

## 16. Challenges, Trade-offs & Lessons Learned

- **Email OTP Delivery Failure → Recovery Codes**: External SMTP/API delivery on free hosting caused signup friction (`d7a8776` → `888bb3f`); solved via 8 single-use hashed recovery codes + admin temporary reset without needing outbound email.
- **SQLite Ephemeral Disk → Dual Postgres Adapter**: Render deploys wiped SQLite; solved via `db_helper.py` + `DATABASE_URL` + `migrate_sqlite_to_postgres.py`.
- **Polling vs. WebSockets**: Short polling with Page Visibility API throttling avoids WebSocket worker complexity on Render's free/starter tier, at the trade-off of higher request volume (~40–50 req/s per 100 active chatters).
- **Single Worker (`--workers 1 --threads 4`)**: Ensures in-memory `Flask-Limiter` consistency without Redis, while DB-backed `locked_until` and `ip_rate_limits` protect across restarts.

---

## 17. Limitations & Future Roadmap

1. **Shared NAT IP Polling Catch**: Under `60 per minute` global IP limits, multiple active chatters sharing a single campus/mobile CGNAT IP could hit `429`; key authenticated API polling by `user_id` or move to Server-Sent Events (SSE).
2. **Finish Blueprint Extraction**: Split remaining routes in `app.py` into `blueprints/auth.py`, `posts.py`, `matches.py`, `api.py`, and `admin.py`.
3. **Alembic & Playwright E2E**: Replace manual migrations in `init_db.py` with Alembic and add headless Chromium E2E tests in CI.
4. **PWA & Localization**: Add `manifest.json`, service worker, Web Push, and Kannada (`kn`) i18n via `Flask-Babel`.

---

## 18. Appendices

- **Appendix A (Full SQL Schema)**: Maintained authoritatively in [`schema.sql`](../schema.sql) and [`init_db.py`](../init_db.py) (all 12 tables summarized in Section 7.2).
- **Appendix B (Full Route Table)**: Documented in Section 9 (all 41 routes across `app.py` and `blueprints/health.py`).
- **Appendix C (HTTP Security Headers & CSP)**:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains` (HTTPS production)
  - `Content-Security-Policy`: `default-src 'self'; script-src 'self' 'nonce-<per_request>' https://cdn.jsdelivr.net https://unpkg.com; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com https://cdnjs.cloudflare.com https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com data:; img-src 'self' data: https://*.tile.openstreetmap.org https://unpkg.com; connect-src 'self' https://nominatim.openstreetmap.org; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`
- **Appendix D (Dependencies)**: `flask>=3.0.0`, `cs50>=9.3.0`, `werkzeug>=3.0.0`, `gunicorn>=21.2.0`, `flask-limiter>=3.5.0`, `sqlalchemy>=2.0.0`, `psycopg[binary]>=3.1.0`, `pytest>=8.0.0` (from `requirements.txt`).
- **Appendix E (Diagram Index)**: `docs/diagrams/01-system-architecture.mmd` through `16-startup-sequence.mmd` (16 total).
- **Appendix F (Open Questions / `NOT CONFIRMED IN CODE`)**:
  1. Live production Render deployment status and active environment variable values on `https://neighbor-grid.onrender.com/` (`NOT CONFIRMED IN CODE` — runtime/hosting state external to git).
  2. Live Chrome DevTools console check for CSP/Leaflet on the latest `234577a` commit (`NOT CONFIRMED IN CODE` — Chrome remote debugging was unavailable locally).
