"""Phase 2 Frontend template, design system, and edge-case test suite for Dearly."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from app import create_app
from app.extensions import db
from app.services.birthday_service import create_birthday
from config import TestingConfig


@pytest.fixture()
def app(tmp_path: Path):
    class TempTestingConfig(TestingConfig):
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    application = create_app(TempTestingConfig)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def _make_png(path: Path) -> Path:
    img = Image.new("RGB", (600, 600), color=(233, 197, 204))
    img.save(path, format="PNG")
    return path


def test_birthday_page_renders_all_five_sections_and_required_copy(app, client, tmp_path: Path):
    photo_path = _make_png(tmp_path / "moment.png")
    with app.app_context():
        b = create_birthday(
            {
                "recipient_name": "Keyy",
                "sender_name": "Ardian",
                "birthday_date": "2026-12-17",
                "greeting_message": "Stay radiant always.",
                "letter_content": "Line one.\n\nLine two.",
                "cover_image": str(photo_path),
                "photos": [
                    {"image_path": str(photo_path), "caption": "Coffee date", "sort_order": 1}
                ],
            },
            upload_root=app.config["UPLOAD_FOLDER"],
        )
        slug = b.slug

    resp = client.get(f"/birthday/{slug}")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    # All five sections & SVG illustrations
    for marker in [
        'id="opening-surprise"',
        'id="birthday-hero"',
        'id="memory-gallery"',
        'id="personal-letter"',
        'id="make-a-wish"',
        'id="opening-envelope"',
        'id="letter-envelope"',
        'id="wish-cake"',
        'id="gallery-lightbox"',
    ]:
        assert marker in html

    # Exact brief copy
    for phrase in [
        "Hey, Someone Special!",
        "I have something special for you.",
        "Open Your Surprise",
        "Happy Birthday, Keyy!",
        "Open My Letter",
        "Close your eyes and make a wish.",
        "Blow The Candle",
        "May all your wishes come true.",
    ]:
        assert phrase in html

    # Lazy loading on gallery image & neutral OG tags (no recipient name in og:title)
    assert 'loading="lazy"' in html
    assert 'property="og:title" content="Dearly — A Little Gift for Someone Special"' in html
    assert 'data-theme="romantic"' in html


def test_birthday_page_handles_missing_optional_fields_gracefully(app, client):
    with app.app_context():
        b = create_birthday({"recipient_name": "Keyy"})
        slug = b.slug

    resp = client.get(f"/birthday/{slug}")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert "Happy Birthday, Keyy!" in html
    assert 'id="music-toggle-btn"' not in html
    assert 'class="hero-cover-frame"' not in html
    assert 'id="gallery-lightbox"' not in html
    assert "Every memory with you is already kept close to the heart." in html


def test_static_css_and_js_assets_are_served(client):
    for asset in [
        "/static/css/main.css",
        "/static/css/animations.css",
        "/static/css/responsive.css",
        "/static/js/main.js",
        "/static/js/opening.js",
        "/static/js/gallery.js",
        "/static/js/letter.js",
        "/static/js/cake.js",
    ]:
        resp = client.get(asset)
        assert resp.status_code == 200, f"Failed to load {asset}"


def test_phase3_animation_libraries_and_no_audio_autoplay(app, client, tmp_path: Path):
    import wave

    wav_path = tmp_path / "soft.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(b"\x00\x00" * 400)

    with app.app_context():
        b = create_birthday(
            {"recipient_name": "Keyy", "music_file": str(wav_path)},
            upload_root=app.config["UPLOAD_FOLDER"],
        )
        slug = b.slug

    resp = client.get(f"/birthday/{slug}")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    # GSAP, ScrollTrigger, and Canvas Confetti scripts included
    assert "gsap.min.js" in html
    assert "ScrollTrigger.min.js" in html
    assert "confetti.browser.min.js" in html

    # Envelope, particles, and candle smoke targets for GSAP
    assert 'id="opening-envelope-flap"' in html
    assert 'id="opening-wax-seal"' in html
    assert 'id="opening-envelope-card"' in html
    assert 'id="hero-particles"' in html
    assert 'class="candle-smoke"' in html

    # Background music present with segment attributes, toggle button, and strictly NO autoplay
    assert 'id="bg-music"' in html
    assert 'data-start-sec="' in html
    assert 'data-end-sec="' in html
    assert "autoplay" not in html.lower()
    assert 'id="music-toggle-btn"' in html

