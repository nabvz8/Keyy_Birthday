"""Application configuration classes for Dearly."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DEFAULT_DEV_SECRET = "dev-only-fallback-key-change-in-prod"


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _default_sqlite_uri() -> str:
    instance_dir = BASE_DIR / "instance"
    instance_dir.mkdir(parents=True, exist_ok=True)
    db_path = instance_dir / "dearly.db"
    return f"sqlite:///{db_path.as_posix()}"


def _default_upload_folder() -> str:
    upload_dir = BASE_DIR / "app" / "static" / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    return str(upload_dir)


class BaseConfig:
    """Shared defaults across all environments."""

    SECRET_KEY: str = os.environ.get("SECRET_KEY") or DEFAULT_DEV_SECRET
    SQLALCHEMY_DATABASE_URI: str = os.environ.get("DATABASE_URL") or _default_sqlite_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False

    APP_BASE_URL: str = os.environ.get("APP_BASE_URL", "http://127.0.0.1:5000").rstrip("/")
    UPLOAD_FOLDER: str = os.environ.get("UPLOAD_FOLDER") or _default_upload_folder()

    MAX_IMAGE_SIZE_MB: int = int(os.environ.get("MAX_IMAGE_SIZE_MB", "10"))
    MAX_AUDIO_SIZE_MB: int = int(os.environ.get("MAX_AUDIO_SIZE_MB", "20"))
    # Allow batch uploading multiple photos + audio in a single Studio form submission
    MAX_CONTENT_LENGTH: int = int(os.environ.get("MAX_REQUEST_SIZE_MB", "100")) * 1024 * 1024

    # Private /studio editor passcode (unset in production disables /studio cleanly)
    STUDIO_PASSWORD: str = os.environ.get("STUDIO_PASSWORD", "")
    STUDIO_MAX_LOGIN_ATTEMPTS: int = 5
    STUDIO_LOCKOUT_SECONDS: int = 300

    ALLOWED_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
        {"jpg", "jpeg", "png", "webp", "gif"}
    )
    ALLOWED_IMAGE_MIMES: frozenset[str] = frozenset(
        {"image/jpeg", "image/png", "image/webp", "image/gif"}
    )
    ALLOWED_AUDIO_EXTENSIONS: frozenset[str] = frozenset({"mp3", "ogg", "wav", "m4a"})
    ALLOWED_AUDIO_MIMES: frozenset[str] = frozenset(
        {
            "audio/mpeg",
            "audio/mp3",
            "audio/ogg",
            "audio/wav",
            "audio/x-wav",
            "audio/mp4",
            "audio/x-m4a",
            "audio/aac",
        }
    )

    IMAGE_MAX_DIMENSION: int = 1600
    IMAGE_WEBP_QUALITY: int = 85

    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    TRUST_PROXY_COUNT: int = int(os.environ.get("TRUST_PROXY_COUNT", "0"))
    ENFORCE_HTTPS: bool = False


class DevelopmentConfig(BaseConfig):
    """Local development settings."""

    DEBUG: bool = True
    TESTING: bool = False


class TestingConfig(BaseConfig):
    """Automated testing settings using an isolated in-memory SQLite database."""

    DEBUG: bool = False
    TESTING: bool = True
    SQLALCHEMY_DATABASE_URI: str = "sqlite:///:memory:"
    SECRET_KEY: str = "test-secret-key"
    STUDIO_PASSWORD: str = "test-studio-pass"


class ProductionConfig(BaseConfig):
    """Production settings with strict secret validation, ProxyFix, and HTTPS defaults."""

    DEBUG: bool = False
    TESTING: bool = False
    SESSION_COOKIE_SECURE: bool = True
    PREFERRED_URL_SCHEME: str = "https"
    TRUST_PROXY_COUNT: int = int(os.environ.get("TRUST_PROXY_COUNT", "1"))
    ENFORCE_HTTPS: bool = _env_bool("ENFORCE_HTTPS", default=False)


CONFIG_MAP: dict[str, type[BaseConfig]] = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(env_name: str | None = None) -> type[BaseConfig]:
    """Return the config class matching the environment name."""
    name = (env_name or os.environ.get("FLASK_ENV") or "development").strip().lower()
    return CONFIG_MAP.get(name, DevelopmentConfig)
