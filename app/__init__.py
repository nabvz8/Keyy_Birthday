"""Application factory for Dearly — Personal Birthday Greeting Website."""

from __future__ import annotations

import os
from pathlib import Path
from sqlite3 import Connection as SQLite3Connection

from flask import Flask, redirect, render_template, request, url_for
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.middleware.proxy_fix import ProxyFix
from whitenoise import WhiteNoise

from app.extensions import db, migrate
from config import DEFAULT_DEV_SECRET, BaseConfig, get_config


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    """Ensure SQLite enforces ON DELETE CASCADE foreign key constraints."""
    if isinstance(dbapi_connection, SQLite3Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def _ensure_sqlite_parent_dir(database_uri: str) -> None:
    """Create the parent directory for file-backed SQLite URIs (e.g. persistent disks)."""
    if not database_uri.startswith("sqlite:///"):
        return
    raw_path = database_uri.removeprefix("sqlite:///")
    if not raw_path or raw_path == ":memory:":
        return
    db_path = Path(raw_path)
    if db_path.parent and str(db_path.parent) not in {".", ""}:
        db_path.parent.mkdir(parents=True, exist_ok=True)


def create_app(config_object: type[BaseConfig] | str | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder="templates",
        static_folder="static",
    )

    if isinstance(config_object, type):
        app.config.from_object(config_object)
    else:
        app.config.from_object(get_config(config_object))

    # Strict SECRET_KEY guard in production
    is_production = not app.debug and not app.testing
    secret_key = (app.config.get("SECRET_KEY") or "").strip()
    if is_production and (not secret_key or secret_key == DEFAULT_DEV_SECRET or secret_key.startswith("change-me")):
        raise RuntimeError(
            "Production deployment requires a strong SECRET_KEY environment variable. "
            "Generate one with: python -c \"import secrets; print(secrets.token_hex(32))\""
        )

    # Ensure persistent directories exist
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    _ensure_sqlite_parent_dir(app.config["SQLALCHEMY_DATABASE_URI"])

    # Initialize extensions
    db.init_app(app)
    from app import models as _models  # noqa: F401

    migrate.init_app(app, db)

    # Register blueprints
    from app.routes import register_blueprints

    register_blueprints(app)

    # Optional HTTPS redirect in production (never redirect internal /health checks)
    @app.before_request
    def enforce_https_if_enabled():
        if (
            app.config.get("ENFORCE_HTTPS")
            and not app.debug
            and request.path != "/health"
            and not request.is_secure
        ):
            secure_url = request.url.replace("http://", "https://", 1)
            return redirect(secure_url, code=301)
        return None

    # Security headers (Referrer-Policy: no-referrer protects unique birthday slugs)
    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if is_production and request.is_secure:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response

    # Register Jinja helpers
    @app.context_processor
    def inject_helpers():
        def media_url(relative_path: str | None) -> str | None:
            if not relative_path:
                return None
            return url_for("birthday.serve_media", filename=relative_path)

        return {"media_url": media_url}

    # Register custom error handlers
    @app.errorhandler(404)
    def handle_not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def handle_server_error(_error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    # Serve static assets efficiently with WhiteNoise outside unit tests
    if not app.testing:
        static_root = os.path.join(app.root_path, "static")
        app.wsgi_app = WhiteNoise(
            app.wsgi_app,
            root=static_root,
            prefix="static/",
            autorefresh=app.debug,
        )

    # Trust reverse-proxy headers (X-Forwarded-For / X-Forwarded-Proto) when configured
    proxy_count = int(app.config.get("TRUST_PROXY_COUNT", 0))
    if proxy_count > 0:
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=proxy_count,
            x_proto=proxy_count,
            x_host=proxy_count,
            x_prefix=proxy_count,
        )

    return app
