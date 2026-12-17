"""Automated Phase 1 Foundation test suite for Dearly."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from app import create_app
from app.extensions import db
from app.models import Birthday, Photo
from app.services.birthday_service import (
    BirthdayValidationError,
    create_birthday,
    generate_unique_slug,
    set_birthday_active,
    update_birthday,
)
from app.services.media_service import (
    MediaValidationError,
    save_audio_from_path,
    save_image_from_path,
)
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


def _make_sample_png(path: Path, size: tuple[int, int] = (2000, 1200)) -> Path:
    img = Image.new("RGB", size, color=(248, 233, 236))
    img.save(path, format="PNG")
    return path


def _make_sample_wav(path: Path) -> Path:
    import wave

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(b"\x00\x00" * 400)
    return path


def test_health_check_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok", "database": "connected"}


def test_landing_page_returns_200(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"A Little Gift for Someone Special." in resp.data


def test_unique_slug_generation(app):
    with app.app_context():
        slug1 = generate_unique_slug()
        slug2 = generate_unique_slug()
        assert slug1 != slug2
        assert len(slug1) >= 32


def test_birthday_route_renders_dynamic_data_and_media(app, client, tmp_path: Path):
    src_img = _make_sample_png(tmp_path / "portrait.png")
    src_audio = _make_sample_wav(tmp_path / "song.wav")

    with app.app_context():
        b = create_birthday(
            {
                "recipient_name": "Keyy",
                "sender_name": "Ardian",
                "birthday_date": "2026-12-17",
                "greeting_title": "Happy Birthday, Keyy!",
                "greeting_message": "Wishing you endless joy.",
                "letter_content": "First paragraph.\n\nSecond paragraph with <script>alert(1)</script>.",
                "cover_image": str(src_img),
                "music_file": str(src_audio),
                "photos": [{"image_path": str(src_img), "caption": "Sweet day", "sort_order": 1}],
            },
            upload_root=app.config["UPLOAD_FOLDER"],
        )
        slug = b.slug
        photo_rel = b.photos[0].image_path
        music_rel = b.music_file

    resp = client.get(f"/birthday/{slug}")
    assert resp.status_code == 200
    assert resp.headers.get("X-Robots-Tag") == "noindex, nofollow"
    html = resp.get_data(as_text=True)
    assert "Happy Birthday, Keyy!" in html
    assert "Wishing you endless joy." in html
    assert "Sweet day" in html
    assert "With love, Ardian" in html
    # Ensure Jinja2 autoescaping neutralized script tag
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html

    # Served WebP photo and audio via /media/<path>
    media_img_resp = client.get(f"/media/{photo_rel}")
    assert media_img_resp.status_code == 200
    assert photo_rel.endswith(".webp")

    media_audio_resp = client.get(f"/media/{music_rel}")
    assert media_audio_resp.status_code == 200


def test_invalid_and_inactive_slug_return_custom_404(app, client):
    resp_missing = client.get("/birthday/nonexistent-token-xyz")
    assert resp_missing.status_code == 404
    assert b"This Little Gift Could Not Be Found" in resp_missing.data

    with app.app_context():
        b = create_birthday({"recipient_name": "Keyy"})
        slug = b.slug
        set_birthday_active(slug, False)

    resp_inactive = client.get(f"/birthday/{slug}")
    assert resp_inactive.status_code == 404
    assert b"This Little Gift Could Not Be Found" in resp_inactive.data


def test_deleting_birthday_cascades_to_photos(app, tmp_path: Path):
    src_img = _make_sample_png(tmp_path / "mem.png", size=(600, 600))
    with app.app_context():
        b = create_birthday(
            {
                "recipient_name": "Keyy",
                "photos": [
                    {"image_path": str(src_img), "caption": "One"},
                    {"image_path": str(src_img), "caption": "Two"},
                ],
            },
            upload_root=app.config["UPLOAD_FOLDER"],
        )
        assert db.session.query(Photo).count() == 2
        db.session.delete(b)
        db.session.commit()
        assert db.session.query(Birthday).count() == 0
        assert db.session.query(Photo).count() == 0


def test_media_service_optimizes_to_webp_and_rejects_invalid_files(app, tmp_path: Path):
    large_png = _make_sample_png(tmp_path / "huge.png", size=(2400, 1800))
    fake_jpg = tmp_path / "spoofed.jpg"
    fake_jpg.write_text("not an image at all", encoding="utf-8")
    fake_mp3 = tmp_path / "spoofed.mp3"
    fake_mp3.write_text("not audio data", encoding="utf-8")

    with app.app_context():
        rel_path = save_image_from_path(large_png, upload_root=app.config["UPLOAD_FOLDER"])
        saved_file = Path(app.config["UPLOAD_FOLDER"]) / rel_path
        assert saved_file.suffix == ".webp"
        with Image.open(saved_file) as optimized:
            assert optimized.format == "WEBP"
            assert max(optimized.size) <= 1600

        with pytest.raises(MediaValidationError):
            save_image_from_path(fake_jpg, upload_root=app.config["UPLOAD_FOLDER"])

        with pytest.raises(MediaValidationError):
            save_audio_from_path(fake_mp3, upload_root=app.config["UPLOAD_FOLDER"])


def test_update_birthday_and_validation(app):
    with app.app_context():
        with pytest.raises(BirthdayValidationError):
            create_birthday({"recipient_name": "   "})

        b = create_birthday({"recipient_name": "Keyy", "greeting_message": "Old"})
        updated = update_birthday(b.slug, {"greeting_message": "New warm message"})
        assert updated.greeting_message == "New warm message"
