"""Phase 4 Integration test suite: DB <-> Frontend, Gallery, Audio, CLI, and 404/Inactive flows."""

from __future__ import annotations

import json
import wave
from pathlib import Path

import pytest
from PIL import Image

import create_birthday as cli
from app import create_app
from app.extensions import db
from app.services.birthday_service import create_birthday, set_birthday_active
from config import TestingConfig


def _create_test_png(path: Path, color: tuple[int, int, int] = (248, 233, 236)) -> Path:
    img = Image.new("RGB", (800, 600), color=color)
    img.save(path, format="PNG")
    return path


def _create_test_wav(path: Path) -> Path:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(b"\x01\x02" * 1000)
    return path


@pytest.fixture()
def app(tmp_path: Path):
    db_file = tmp_path / "integration.db"

    class IntegrationConfig(TestingConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file.as_posix()}"
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    application = create_app(IntegrationConfig)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def test_dynamic_content_unicode_and_photo_sort_order(app, client, tmp_path: Path):
    p1 = _create_test_png(tmp_path / "one.png", (248, 233, 236))
    p2 = _create_test_png(tmp_path / "two.png", (233, 197, 204))
    p3 = _create_test_png(tmp_path / "three.png", (197, 139, 152))

    with app.app_context():
        b = create_birthday(
            {
                "recipient_name": "Keyy 🌸",
                "sender_name": "Ardian",
                "birthday_date": "2026-12-17",
                "greeting_message": "Selamat ulang tahun — semoga semua harimu hangat dan penuh tawa.",
                "letter_content": "Paragraf pertama dalam Bahasa Indonesia.\n\nParagraf kedua penuh doa baik.",
                "photos": [
                    {"image_path": str(p3), "caption": "Third Moment", "sort_order": 3},
                    {"image_path": str(p1), "caption": "First Moment", "sort_order": 1},
                    {"image_path": str(p2), "caption": "Second Moment", "sort_order": 2},
                ],
            },
            upload_root=app.config["UPLOAD_FOLDER"],
        )
        slug = b.slug

    resp = client.get(f"/birthday/{slug}")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    # Default title uses recipient_name dynamically when greeting_title is omitted
    assert "Happy Birthday, Keyy 🌸!" in html
    assert "Selamat ulang tahun — semoga semua harimu hangat dan penuh tawa." in html
    assert "Paragraf pertama dalam Bahasa Indonesia." in html
    assert "Paragraf kedua penuh doa baik." in html
    assert "December 17, 2026" in html

    # Photos must appear in sort_order (1 -> 2 -> 3), not insertion order
    idx_1 = html.index("First Moment")
    idx_2 = html.index("Second Moment")
    idx_3 = html.index("Third Moment")
    assert idx_1 < idx_2 < idx_3


def test_gallery_webp_delivery_audio_range_and_path_traversal_blocked(app, client, tmp_path: Path):
    img_path = _create_test_png(tmp_path / "gallery_pic.png")
    wav_path = _create_test_wav(tmp_path / "theme_song.wav")

    with app.app_context():
        b = create_birthday(
            {
                "recipient_name": "Keyy",
                "cover_image": str(img_path),
                "music_file": str(wav_path),
                "photos": [{"image_path": str(img_path), "caption": "Sunset", "sort_order": 1}],
            },
            upload_root=app.config["UPLOAD_FOLDER"],
        )
        cover_rel = b.cover_image
        photo_rel = b.photos[0].image_path
        audio_rel = b.music_file

    # Cover & gallery photo delivered as WebP with Cache-Control
    for rel in (cover_rel, photo_rel):
        r = client.get(f"/media/{rel}")
        assert r.status_code == 200
        assert "webp" in (r.content_type or "").lower()
        assert "max-age=" in (r.headers.get("Cache-Control") or "")

    # Background music supports HTTP Range requests (needed for Safari/Chrome audio playback)
    audio_resp = client.get(f"/media/{audio_rel}", headers={"Range": "bytes=0-127"})
    assert audio_resp.status_code == 206
    assert len(audio_resp.data) == 128

    # Missing file and path traversal attempts return 404
    assert client.get("/media/photos/does-not-exist.webp").status_code == 404
    assert client.get("/media/../../config.py").status_code == 404


def test_full_active_deactivate_reactivate_flow(app, client):
    with app.app_context():
        b = create_birthday({"recipient_name": "Keyy"})
        slug = b.slug

    # Active -> 200
    assert client.get(f"/birthday/{slug}").status_code == 200

    # Deactivated -> custom 404
    with app.app_context():
        set_birthday_active(slug, False)
    resp_off = client.get(f"/birthday/{slug}")
    assert resp_off.status_code == 404
    assert "This Little Gift Could Not Be Found" in resp_off.get_data(as_text=True)

    # Reactivated -> 200 again
    with app.app_context():
        set_birthday_active(slug, True)
    assert client.get(f"/birthday/{slug}").status_code == 200


def test_cli_end_to_end_file_update_list_and_toggle(monkeypatch, tmp_path: Path, capsys):
    db_file = tmp_path / "cli_e2e.db"
    upload_dir = tmp_path / "cli_uploads"
    pic = _create_test_png(tmp_path / "cli_photo.png")
    wav = _create_test_wav(tmp_path / "cli_music.wav")

    class CliTestConfig(TestingConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file.as_posix()}"
        UPLOAD_FOLDER = str(upload_dir)
        APP_BASE_URL = "https://dearly.example.com"

    def _make_cli_app():
        a = create_app(CliTestConfig)
        with a.app_context():
            db.create_all()
        return a

    monkeypatch.setattr(cli, "create_app", _make_cli_app)

    seed_file = tmp_path / "seed.json"
    seed_file.write_text(
        json.dumps(
            {
                "recipient_name": "Keyy",
                "sender_name": "Yours",
                "greeting_message": "Initial message",
                "letter_content": "Initial letter.",
                "music_file": str(wav),
                "photos": [{"image_path": str(pic), "caption": "CLI Photo", "sort_order": 1}],
            }
        ),
        encoding="utf-8",
    )

    # 1. Create via --file
    assert cli.main(["--file", str(seed_file)]) == 0
    out = capsys.readouterr().out
    assert "https://dearly.example.com/birthday/" in out
    slug_line = [ln for ln in out.splitlines() if ln.startswith("Slug")][0]
    slug = slug_line.split(":", 1)[1].strip()

    # 2. Update via --update + --file
    update_file = tmp_path / "update.json"
    update_file.write_text(
        json.dumps({"greeting_message": "Updated warm message"}), encoding="utf-8"
    )
    assert cli.main(["--update", slug, "--file", str(update_file)]) == 0
    assert "Birthday updated successfully!" in capsys.readouterr().out

    # 3. Verify live HTTP rendering via Flask test client
    app = _make_cli_app()
    client = app.test_client()
    r = client.get(f"/birthday/{slug}")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "Updated warm message" in html
    assert "CLI Photo" in html
    assert 'id="bg-music"' in html

    # 4. Deactivate -> 404, Activate -> 200, List -> shows slug
    assert cli.main(["--deactivate", slug]) == 0
    capsys.readouterr()
    assert client.get(f"/birthday/{slug}").status_code == 404

    assert cli.main(["--activate", slug]) == 0
    capsys.readouterr()
    assert client.get(f"/birthday/{slug}").status_code == 200

    assert cli.main(["--list"]) == 0
    assert slug in capsys.readouterr().out
