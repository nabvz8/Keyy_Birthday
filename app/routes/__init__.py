"""Blueprint registration for Dearly."""

from __future__ import annotations

from flask import Flask

from app.routes.birthday import birthday_bp
from app.routes.studio import studio_bp


def register_blueprints(app: Flask) -> None:
    """Attach all application blueprints to the Flask app."""
    app.register_blueprint(birthday_bp)
    app.register_blueprint(studio_bp)
