"""CLI utility to create, update, list, and manage Dearly birthday greeting pages.

Usage examples:
    python create_birthday.py --demo
    python create_birthday.py --file sample_birthday.example.json
    python create_birthday.py --update <slug> --file updated.json
    python create_birthday.py --list
    python create_birthday.py --deactivate <slug>
    python create_birthday.py --activate <slug>
    python create_birthday.py            # Interactive wizard
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import tempfile
import wave
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw

from app import create_app
from app.services.birthday_service import (
    BirthdayNotFoundError,
    BirthdayValidationError,
    create_birthday,
    list_birthdays,
    set_birthday_active,
    update_birthday,
)
from app.services.media_service import MediaValidationError


def _create_pastel_demo_image(
    dest: Path,
    size: tuple[int, int],
    top_rgb: tuple[int, int, int],
    bottom_rgb: tuple[int, int, int],
    accent_rgb: tuple[int, int, int],
) -> Path:
    """Generate a soft romantic gradient illustration with subtle botanical rings for demo testing."""
    width, height = size
    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)

    for y in range(height):
        ratio = y / max(height - 1, 1)
        r = int(top_rgb[0] + (bottom_rgb[0] - top_rgb[0]) * ratio)
        g = int(top_rgb[1] + (bottom_rgb[1] - top_rgb[1]) * ratio)
        b = int(top_rgb[2] + (bottom_rgb[2] - top_rgb[2]) * ratio)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    cx, cy = width // 2, height // 2
    radius = min(width, height) // 3
    draw.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        outline=accent_rgb,
        width=4,
    )
    inner_r = int(radius * 0.72)
    draw.ellipse(
        [cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r],
        outline=(255, 249, 245),
        width=2,
    )
    img.save(dest, format="PNG")
    return dest


def _create_soft_demo_wav(dest: Path, duration_sec: float = 4.0) -> Path:
    """Synthesize a gentle music-box arpeggio WAV clip for testing audio controls."""
    sample_rate = 22050
    notes = [523.25, 659.25, 783.99, 1046.50, 783.99, 659.25, 587.33, 659.25]
    total_samples = int(sample_rate * duration_sec)
    samples_per_note = total_samples // len(notes)

    frames = bytearray()
    for i in range(total_samples):
        note_idx = min(i // samples_per_note, len(notes) - 1)
        local_i = i - note_idx * samples_per_note
        t_local = local_i / sample_rate
        note_dur = samples_per_note / sample_rate

        # Soft bell-like envelope
        attack = min(t_local / 0.03, 1.0)
        decay = math.exp(-3.5 * (t_local / max(note_dur, 0.01)))
        amp = 0.22 * attack * decay

        freq = notes[note_idx]
        sample = amp * (
            math.sin(2.0 * math.pi * freq * t_local)
            + 0.25 * math.sin(4.0 * math.pi * freq * t_local)
        )
        clamped = max(-1.0, min(1.0, sample))
        frames.extend(struct.pack("<h", int(clamped * 32767)))

    with wave.open(str(dest), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return dest


def _run_demo_mode(app) -> None:
    """Generate a realistic Romantic Minimalist demo birthday with WebP images and soft audio."""
    with tempfile.TemporaryDirectory(prefix="dearly_demo_") as tmpdir:
        tmp = Path(tmpdir)
        cover_path = _create_pastel_demo_image(
            tmp / "cover_portrait.png",
            (960, 1120),
            (248, 233, 236),
            (233, 197, 204),
            (197, 139, 152),
        )
        demo_specs = [
            (
                "memory_1.png",
                (1000, 1000),
                (255, 249, 245),
                (248, 233, 236),
                (197, 139, 152),
                "That quiet afternoon coffee that turned into hours of laughter.",
            ),
            (
                "memory_2.png",
                (1000, 1150),
                (248, 233, 236),
                (238, 212, 218),
                (109, 81, 88),
                "Golden hour walks where everything felt effortless.",
            ),
            (
                "memory_3.png",
                (1100, 950),
                (252, 242, 240),
                (233, 197, 204),
                (197, 139, 152),
                "A small moment I still smile about every single week.",
            ),
            (
                "memory_4.png",
                (1000, 1000),
                (246, 228, 233),
                (255, 249, 245),
                (109, 81, 88),
                "Here is to a hundred more memories just like this.",
            ),
        ]
        photos_payload = []
        for idx, (fname, size, c1, c2, accent, caption) in enumerate(demo_specs, start=1):
            p = _create_pastel_demo_image(tmp / fname, size, c1, c2, accent)
            photos_payload.append({"image_path": str(p), "caption": caption, "sort_order": idx})

        music_path = _create_soft_demo_wav(tmp / "dearly_demo_melody.wav")

        payload = {
            "recipient_name": "Keyy",
            "sender_name": "Yours Always",
            "birthday_date": date.today().isoformat(),
            "greeting_title": "Happy Birthday, Keyy!",
            "greeting_message": (
                "Wishing you a year filled with soft mornings, gentle joy, "
                "and every little thing that makes your heart feel at home."
            ),
            "letter_content": (
                "Happy birthday to someone who makes ordinary days feel unmistakably bright.\n\n"
                "Thank you for every warm conversation, every shared laugh, and the quiet kindness "
                "you carry into every room you walk into. Watching you grow into the person you are "
                "today has been one of my favorite privileges.\n\n"
                "May this new chapter bring you calm skies, bold dreams fulfilled, and endless reasons "
                "to smile — today and all the days after."
            ),
            "cover_image": str(cover_path),
            "music_file": str(music_path),
            "theme": "romantic",
            "is_active": True,
            "photos": photos_payload,
        }

        birthday = create_birthday(payload, upload_root=app.config["UPLOAD_FOLDER"])
        _print_birthday_summary(app, birthday, header="Demo birthday created successfully!")


def _load_json_payload(file_path: str) -> tuple[dict, Path]:
    path = Path(file_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"JSON file not found: {file_path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise BirthdayValidationError("JSON root must be an object.")
    return data, path.parent


def _prompt_interactive_payload() -> dict:
    print("\n=== Dearly — Create a Personal Birthday Greeting ===\n")
    recipient_name = input("Recipient name (required): ").strip()
    sender_name = input("Sender name (optional): ").strip()
    birthday_date = input("Birthday date YYYY-MM-DD (optional): ").strip()
    greeting_title = input(
        f"Greeting title [default: Happy Birthday, {recipient_name or 'Someone Special'}!]: "
    ).strip()
    greeting_message = input("Short greeting message (optional): ").strip()

    print("\nPersonal letter content (enter multiple lines; type END on a new line to finish, or leave blank):")
    letter_lines: list[str] = []
    while True:
        line = input()
        if line.strip() == "END":
            break
        if not line and not letter_lines:
            break
        letter_lines.append(line)
    letter_content = "\n".join(letter_lines).strip()

    cover_image = input("\nCover image path (optional): ").strip()
    music_file = input("Background music path (.mp3/.wav/.ogg/.m4a, optional): ").strip()

    photos: list[dict] = []
    print("\nMemory gallery photos (leave image path blank when finished):")
    idx = 1
    while True:
        img_path = input(f"  Photo #{idx} path: ").strip()
        if not img_path:
            break
        caption = input(f"  Photo #{idx} caption (optional): ").strip()
        photos.append({"image_path": img_path, "caption": caption, "sort_order": idx})
        idx += 1

    return {
        "recipient_name": recipient_name,
        "sender_name": sender_name or None,
        "birthday_date": birthday_date or None,
        "greeting_title": greeting_title or None,
        "greeting_message": greeting_message or None,
        "letter_content": letter_content or None,
        "cover_image": cover_image or None,
        "music_file": music_file or None,
        "theme": "romantic",
        "is_active": True,
        "photos": photos,
    }


def _print_birthday_summary(app, birthday, header: str) -> None:
    base_url = app.config.get("APP_BASE_URL", "http://127.0.0.1:5000").rstrip("/")
    full_url = f"{base_url}/birthday/{birthday.slug}"
    print(f"\n{header}")
    print("-" * 60)
    print(f"Recipient : {birthday.recipient_name}")
    print(f"Sender    : {birthday.sender_name or '-'}")
    print(f"Date      : {birthday.birthday_date.isoformat() if birthday.birthday_date else '-'}")
    print(f"Theme     : {birthday.theme}")
    print(f"Active    : {birthday.is_active}")
    print(f"Photos    : {len(birthday.photos)}")
    print(f"Music     : {birthday.music_file or '-'}")
    print(f"Slug      : {birthday.slug}")
    print(f"URL       : {full_url}")
    print("-" * 60)


def _print_list(app) -> None:
    base_url = app.config.get("APP_BASE_URL", "http://127.0.0.1:5000").rstrip("/")
    items = list_birthdays()
    if not items:
        print("No birthday pages found yet. Run `python create_birthday.py --demo` to create one.")
        return
    print(f"\nFound {len(items)} birthday page(s):\n")
    for b in items:
        status = "ACTIVE" if b.is_active else "INACTIVE"
        print(f"  [{status}] {b.recipient_name} | photos={len(b.photos)} | slug={b.slug}")
        print(f"           {base_url}/birthday/{b.slug}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Manage Dearly personal birthday greeting pages."
    )
    parser.add_argument(
        "--file",
        dest="json_file",
        help="Path to a JSON file describing the birthday content and media paths.",
    )
    parser.add_argument(
        "--update",
        dest="update_slug",
        help="Update an existing birthday identified by its slug (requires --file).",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Create a realistic demo birthday with generated WebP photos and soft audio.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all stored birthdays and their unique URLs.",
    )
    parser.add_argument(
        "--activate",
        dest="activate_slug",
        help="Activate an existing birthday page by slug.",
    )
    parser.add_argument(
        "--deactivate",
        dest="deactivate_slug",
        help="Deactivate an existing birthday page by slug (returns 404 publicly).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    app = create_app()
    with app.app_context():
        try:
            if args.list:
                _print_list(app)
                return 0

            if args.activate_slug:
                b = set_birthday_active(args.activate_slug, True)
                _print_birthday_summary(app, b, header="Birthday page activated.")
                return 0

            if args.deactivate_slug:
                b = set_birthday_active(args.deactivate_slug, False)
                _print_birthday_summary(app, b, header="Birthday page deactivated.")
                return 0

            if args.demo:
                _run_demo_mode(app)
                return 0

            if args.update_slug:
                if not args.json_file:
                    parser.error("--update requires --file <path.json>.")
                payload, base_dir = _load_json_payload(args.json_file)
                b = update_birthday(
                    args.update_slug,
                    payload,
                    upload_root=app.config["UPLOAD_FOLDER"],
                    source_base_dir=base_dir,
                )
                _print_birthday_summary(app, b, header="Birthday updated successfully!")
                return 0

            if args.json_file:
                payload, base_dir = _load_json_payload(args.json_file)
                b = create_birthday(
                    payload,
                    upload_root=app.config["UPLOAD_FOLDER"],
                    source_base_dir=base_dir,
                )
                _print_birthday_summary(app, b, header="Birthday created successfully!")
                return 0

            payload = _prompt_interactive_payload()
            b = create_birthday(
                payload,
                upload_root=app.config["UPLOAD_FOLDER"],
                source_base_dir=Path.cwd(),
            )
            _print_birthday_summary(app, b, header="Birthday created successfully!")
            return 0

        except (
            BirthdayValidationError,
            BirthdayNotFoundError,
            MediaValidationError,
            FileNotFoundError,
            json.JSONDecodeError,
        ) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
