"""Phase 5 Production configuration, security headers, ProxyFix, and HTTPS hardening tests."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from app import create_app
from app.extensions import db
from config import DEFAULT_DEV_SECRET, ProductionConfig


def test_production_rejects_default_or_empty_secret_key(tmp_path: Path):
    class InsecureProdConfig(ProductionConfig):
        SECRET_KEY = DEFAULT_DEV_SECRET
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{(tmp_path / 'prod.db').as_posix()}"
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    with pytest.raises(RuntimeError, match="strong SECRET_KEY"):
        create_app(InsecureProdConfig)


def test_production_security_headers_proxyfix_hsts_and_https_redirect(tmp_path: Path):
    nested_db = tmp_path / "persistent_disk" / "db" / "dearly.db"
    nested_uploads = tmp_path / "persistent_disk" / "uploads"

    class HardenedProdConfig(ProductionConfig):
        SECRET_KEY = "a" * 64
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{nested_db.as_posix()}"
        UPLOAD_FOLDER = str(nested_uploads)
        TRUST_PROXY_COUNT = 1
        ENFORCE_HTTPS = True

    app = create_app(HardenedProdConfig)

    # Persistent directories auto-created
    assert nested_db.parent.is_dir()
    assert nested_uploads.is_dir()

    with app.app_context():
        db.create_all()

    client = app.test_client()

    # 1. Plain HTTP request is redirected 301 -> HTTPS
    resp_http = client.get("/", base_url="http://dearly.example.com")
    assert resp_http.status_code == 301
    assert resp_http.headers["Location"] == "https://dearly.example.com/"

    # 2. Internal /health check stays 200 without HTTPS redirect
    resp_health = client.get("/health", base_url="http://dearly.example.com")
    assert resp_health.status_code == 200
    assert resp_health.get_json() == {"status": "ok", "database": "connected"}

    # 3. Proxied HTTPS request (via X-Forwarded-Proto) passes cleanly with security headers & HSTS
    resp_https = client.get(
        "/",
        base_url="http://dearly.example.com",
        headers={"X-Forwarded-Proto": "https"},
    )
    assert resp_https.status_code == 200
    assert resp_https.headers["X-Content-Type-Options"] == "nosniff"
    assert resp_https.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert resp_https.headers["Referrer-Policy"] == "no-referrer"
    assert "max-age=31536000" in resp_https.headers["Strict-Transport-Security"]


def test_gunicorn_config_and_entrypoint_are_valid():
    root = Path(__file__).resolve().parent.parent
    gunicorn_path = root / "gunicorn.conf.py"
    spec = importlib.util.spec_from_file_location("gunicorn_conf", gunicorn_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.workers >= 1
    assert module.threads >= 1
    assert module.bind.startswith("0.0.0.0:")

    entrypoint_bytes = (root / "deploy" / "entrypoint.sh").read_bytes()
    assert b"\r\n" not in entrypoint_bytes, "deploy/entrypoint.sh must use LF line endings for Linux containers"
    assert entrypoint_bytes.startswith(b"#!/bin/sh\n")
