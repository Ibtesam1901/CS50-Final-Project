"""
Structured JSON logging and optional Sentry initialization for NeighborGrid.

AI Citation (CS50x Final Project): Observability middleware generated with assistance from Google Antigravity / Gemini.
"""

import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from flask import g, has_request_context, request, session


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON for log aggregators."""

    def format(self, record):
        payload = {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if has_request_context():
            payload["request_id"] = getattr(g, "request_id", None)
            payload["method"] = request.method
            payload["path"] = request.path
            payload["user_id"] = session.get("user_id")
        if hasattr(record, "status_code"):
            payload["status_code"] = record.status_code
        if hasattr(record, "duration_ms"):
            payload["duration_ms"] = record.duration_ms
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_observability(app):
    """Attach structured logging, request IDs, timing, and optional Sentry."""
    handler = logging.StreamHandler()
    if os.environ.get("LOG_FORMAT", "json").lower() == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s"))

    app.logger.handlers.clear()
    app.logger.addHandler(handler)
    app.logger.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())

    sentry_dsn = os.environ.get("SENTRY_DSN", "").strip()
    if sentry_dsn:
        try:
            import sentry_sdk
            from sentry_sdk.integrations.flask import FlaskIntegration

            def _scrub(event, _hint):
                req = event.get("request", {})
                if isinstance(req.get("data"), dict):
                    for key in ("password", "confirmation", "csrf_token", "email", "phone"):
                        if key in req["data"]:
                            req["data"][key] = "[Filtered]"
                return event

            sentry_sdk.init(
                dsn=sentry_dsn,
                integrations=[FlaskIntegration()],
                traces_sample_rate=float(os.environ.get("SENTRY_TRACES_RATE", "0.1")),
                before_send=_scrub,
            )
        except ImportError:
            app.logger.warning("SENTRY_DSN is set but sentry-sdk is not installed.")

    @app.before_request
    def _start_request_timer():
        g.request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        g.request_start = time.perf_counter()

    @app.after_request
    def _attach_request_headers_and_log(response):
        req_id = getattr(g, "request_id", None)
        if req_id:
            response.headers["X-Request-ID"] = req_id
        start = getattr(g, "request_start", None)
        duration_ms = round((time.perf_counter() - start) * 1000, 2) if start else None
        if not request.path.startswith("/static/"):
            app.logger.info(
                "http_request",
                extra={"status_code": response.status_code, "duration_ms": duration_ms},
            )
        return response
