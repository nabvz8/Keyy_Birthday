"""Automated tests for Dearly Studio (/studio) authentication, CSRF, uploads, and isolation."""

from __future__ import annotations

import io
import re
import wave
from pathlib import Path

import pytest
from PIL import Image

from app import create_app
from app.extensions import db
from app.models import Birthday, Photo
from app.routes import studio as studio_routes
from config import ProductionConfig, TestingConfig


def _png_bytes(color: tuple[int, int, int] = (248, 233, 236)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (900, 700), color=color).save(buf, format="PNG")
    return buf.getvalue()


def _wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(b"\x00\x01" * 600)
    return buf.getvalue()


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match is not None, "CSRF token input not found in form HTML"
    return match.group(1)


@pytest.fixture()
def app(tmp_path: Path):
    studio_routes._FAILED_LOGINS.clear()

    class StudioTestConfig(TestingConfig):
        UPLOAD_FOLDER = str(tmp_path / "uploads")
        STUDIO_PASSWORD = "secret-studio-pass"

    application = create_app(StudioTestConfig)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def _login_studio(client, password: str = "secret-studio-pass"):
    page = client.get("/studio/login")
    csrf = _extract_csrf(page.get_data(as_text=True))
    return client.post(
        "/studio/login",
        data={"csrf_token": csrf, "password": password},
        follow_redirects=False,
    )


def test_studio_requires_login_and_enforces_rate_limit(client):
    # Unauthenticated access redirects to /studio/login
    r = client.get("/studio")
    assert r.status_code == 302
    assert "/studio/login" in r.headers["Location"]

    # Wrong password returns 401 and triggers 429 after 5 failed attempts
    for _ in range(5):
        bad = _login_studio(client, password="wrong-password")
        assert bad.status_code == 401

    locked = _login_studio(client, password="secret-studio-pass")
    assert locked.status_code == 429


def test_studio_disabled_in_production_when_password_unset(tmp_path: Path):
    class UnconfiguredStudioProd(ProductionConfig):
        SECRET_KEY = "b" * 64
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{(tmp_path / 'p.db').as_posix()}"
        UPLOAD_FOLDER = str(tmp_path / "uploads")
        STUDIO_PASSWORD = ""

    prod_app = create_app(UnconfiguredStudioProd)
    c = prod_app.test_client()
    assert c.get("/studio", base_url="https://dearly.example.com").status_code == 404
    assert c.get("/studio/login", base_url="https://dearly.example.com").status_code == 404


def test_studio_create_edit_reorder_delete_and_public_isolation(app, client):
    login_resp = _login_studio(client)
    assert login_resp.status_code == 302

    # 1. Open /studio/new and submit multipart form with cover, audio, and 2 gallery photos
    new_page = client.get("/studio/new")
    assert new_page.status_code == 200
    assert new_page.headers.get("X-Robots-Tag") == "noindex, nofollow"
    csrf = _extract_csrf(new_page.get_data(as_text=True))

    create_resp = client.post(
        "/studio/new",
        data={
            "csrf_token": csrf,
            "recipient_name": "Keyy",
            "sender_name": "Ardian",
            "birthday_date": "2026-12-20",
            "greeting_title": "Happy Birthday, Keyy!",
            "greeting_message": "Always wishing you the best.",
            "letter_content": "First note.\n\nSecond note.",
            "is_active": "on",
            "cover_image": (io.BytesIO(_png_bytes()), "cover.png"),
            "music_file": (io.BytesIO(_wav_bytes()), "song.wav"),
            "new_photos": [
                (io.BytesIO(_png_bytes((248, 233, 236))), "pic1.png"),
                (io.BytesIO(_png_bytes((233, 197, 204))), "pic2.png"),
            ],
            "new_photo_captions": ["Photo One", "Photo Two"],
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert create_resp.status_code == 200
    assert "berhasil dibuat!" in create_resp.get_data(as_text=True)

    with app.app_context():
        b = db.session.query(Birthday).first()
        assert b is not None
        slug = b.slug
        assert b.cover_image and b.cover_image.endswith(".webp")
        assert b.music_file and b.music_file.endswith(".wav")
        assert len(b.photos) == 2
        p1_id, p2_id = b.photos[0].id, b.photos[1].id
        cover_path = Path(app.config["UPLOAD_FOLDER"]) / b.cover_image
        assert cover_path.is_file()

    # 2. Public pages must NEVER expose any link or mention of /studio
    landing_html = client.get("/").get_data(as_text=True)
    birthday_html = client.get(f"/birthday/{slug}").get_data(as_text=True)
    assert "/studio" not in landing_html
    assert "/studio" not in birthday_html
    assert "Photo One" in birthday_html
    assert "Photo Two" in birthday_html
    assert birthday_html.index("Photo One") < birthday_html.index("Photo Two")

    # 3. Edit page: reverse photo order (p2 before p1), update caption, verify public order flips
    edit_page = client.get(f"/studio/{slug}/edit")
    csrf = _extract_csrf(edit_page.get_data(as_text=True))
    edit_resp = client.post(
        f"/studio/{slug}/edit",
        data={
            "csrf_token": csrf,
            "recipient_name": "Keyy",
            "sender_name": "Ardian",
            "birthday_date": "2026-12-20",
            "greeting_message": "Updated via Studio!",
            "letter_content": "Updated letter.",
            "is_active": "on",
            "existing_photo_id": [str(p2_id), str(p1_id)],
            f"existing_caption_{p2_id}": "Now First!",
            f"existing_caption_{p1_id}": "Now Second!",
            f"delete_photo_{p2_id}": "0",
            f"delete_photo_{p1_id}": "0",
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200

    reordered_html = client.get(f"/birthday/{slug}").get_data(as_text=True)
    assert "Updated via Studio!" in reordered_html
    assert reordered_html.index("Now First!") < reordered_html.index("Now Second!")

    # 4. Reject POST without valid CSRF token
    bad_csrf = client.post(f"/studio/{slug}/toggle", data={"csrf_token": "invalid"})
    assert bad_csrf.status_code == 400

    # 5. Delete birthday via Studio cleans DB and removes uploaded files
    dash = client.get("/studio")
    csrf = _extract_csrf(dash.get_data(as_text=True))
    del_resp = client.post(
        f"/studio/{slug}/delete",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    assert del_resp.status_code == 200
    assert not cover_path.exists()
    with app.app_context():
        assert db.session.query(Birthday).count() == 0
        assert db.session.query(Photo).count() == 0


def test_studio_polaroid_crop_recrop_and_audio_segment(app, client):
    import json

    login_resp = _login_studio(client)
    assert login_resp.status_code == 302

    # Prepare 1600x800 landscape gallery image & 1000x1000 square cover image
    landscape_buf = io.BytesIO()
    Image.new("RGB", (1600, 800), color=(248, 233, 236)).save(landscape_buf, format="PNG")
    square_buf = io.BytesIO()
    Image.new("RGB", (1000, 1000), color=(233, 197, 204)).save(square_buf, format="PNG")

    new_page = client.get("/studio/new")
    csrf = _extract_csrf(new_page.get_data(as_text=True))

    # Create with 4:5 cover crop, 1:1 polaroid crop, and custom audio segment (00:42 -> 01:35)
    resp = client.post(
        "/studio/new",
        data={
            "csrf_token": csrf,
            "recipient_name": "Keyy",
            "is_active": "on",
            "cover_image": (io.BytesIO(square_buf.getvalue()), "cover.png"),
            "cover_crop": json.dumps({"x": 0.1, "y": 0.0, "width": 0.8, "height": 1.0}),
            "music_file": (io.BytesIO(_wav_bytes()), "chorus.wav"),
            "music_start_sec": "42",
            "music_end_sec": "95",
            "new_photos": [(io.BytesIO(landscape_buf.getvalue()), "wide.png")],
            "new_photo_captions": ["Cropped Polaroid"],
            "new_photo_crops": [json.dumps({"x": 0.25, "y": 0.0, "width": 0.5, "height": 1.0})],
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200

    with app.app_context():
        b = db.session.query(Birthday).first()
        assert b is not None
        slug = b.slug
        assert b.music_start_sec == 42.0
        assert b.music_end_sec == 95.0

        cover_file = Path(app.config["UPLOAD_FOLDER"]) / b.cover_image
        with Image.open(cover_file) as cover_im:
            assert cover_im.size == (800, 1000)

        old_photo_rel = b.photos[0].image_path
        old_photo_file = Path(app.config["UPLOAD_FOLDER"]) / old_photo_rel
        photo_id = b.photos[0].id
        with Image.open(old_photo_file) as photo_im:
            assert photo_im.size == (800, 800)

    # Verify public birthday HTML exposes data-start-sec and data-end-sec on #bg-music
    pub_html = client.get(f"/birthday/{slug}").get_data(as_text=True)
    assert 'data-start-sec="42.0"' in pub_html
    assert 'data-end-sec="95.0"' in pub_html

    # Re-crop existing photo (zoom 2x center -> 400x400) & verify old file replaced
    edit_page = client.get(f"/studio/{slug}/edit")
    csrf = _extract_csrf(edit_page.get_data(as_text=True))
    recrop_resp = client.post(
        f"/studio/{slug}/edit",
        data={
            "csrf_token": csrf,
            "recipient_name": "Keyy",
            "is_active": "on",
            "music_start_sec": "10",
            "music_end_sec": "45",
            "existing_photo_id": [str(photo_id)],
            f"existing_caption_{photo_id}": "Zoomed Polaroid",
            f"delete_photo_{photo_id}": "0",
            f"existing_crop_{photo_id}": json.dumps({"x": 0.25, "y": 0.25, "width": 0.5, "height": 0.5}),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert recrop_resp.status_code == 200

    with app.app_context():
        b = db.session.query(Birthday).first()
        assert b.music_start_sec == 10.0
        assert b.music_end_sec == 45.0
        new_photo_rel = b.photos[0].image_path
        assert new_photo_rel != old_photo_rel
        assert not old_photo_file.exists()
        with Image.open(Path(app.config["UPLOAD_FOLDER"]) / new_photo_rel) as recropped_im:
            assert recropped_im.size == (400, 400)

    # Reject invalid music segment where end <= start
    edit_page = client.get(f"/studio/{slug}/edit")
    csrf = _extract_csrf(edit_page.get_data(as_text=True))
    bad_seg = client.post(
        f"/studio/{slug}/edit",
        data={
            "csrf_token": csrf,
            "recipient_name": "Keyy",
            "is_active": "on",
            "music_start_sec": "60",
            "music_end_sec": "30",
        },
        content_type="multipart/form-data",
    )
    assert bad_seg.status_code == 400
    assert "minimal 1 detik" in bad_seg.get_data(as_text=True)

