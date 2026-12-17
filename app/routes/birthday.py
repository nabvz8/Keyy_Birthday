"""Public routes for Dearly birthday greeting pages, media delivery, and health check."""

from __future__ import annotations

from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    jsonify,
    make_response,
    render_template,
    send_from_directory,
)
from sqlalchemy import text

from app.extensions import db
from app.services.birthday_service import get_active_birthday_by_slug

birthday_bp = Blueprint("birthday", __name__)


@birthday_bp.get("/")
def landing():
    """Minimalist information landing page for Dearly."""
    return render_template("landing.html")


@birthday_bp.get("/birthday/<slug>")
def show_birthday(slug: str):
    """Render a personal birthday greeting page by its unique token slug."""
    birthday = get_active_birthday_by_slug(slug)
    if birthday is None:
        abort(404)

    response = make_response(
        render_template(
            "birthday/index.html",
            birthday=birthday,
            photos=birthday.photos,
        )
    )
    # Prevent search engines from indexing personal surprise links
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


@birthday_bp.get("/media/<path:filename>")
def serve_media(filename: str):
    """Safely serve uploaded media (photos, cover images, audio) from UPLOAD_FOLDER."""
    upload_root = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    target = (upload_root / filename).resolve()
    try:
        target.relative_to(upload_root)
    except ValueError:
        abort(404)

    if not target.is_file():
        abort(404)

    response = send_from_directory(upload_root, filename, conditional=True)
    response.headers["Cache-Control"] = "public, max-age=604800"
    return response


@birthday_bp.get("/health")
def health_check():
    """Health check endpoint verifying app and SQLite database connectivity."""
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "ok", "database": "connected"}), 200
    except Exception:
        current_app.logger.exception("Health check database connectivity failed.")
        return jsonify({"status": "error", "database": "disconnected"}), 500
