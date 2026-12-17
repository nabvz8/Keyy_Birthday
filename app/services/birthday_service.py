"""Domain service for creating, querying, and managing Birthday greetings."""

from __future__ import annotations

import secrets
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models import Birthday, Photo
from app.services.media_service import (
    crop_existing_image,
    delete_media_file,
    parse_crop_box,
    save_audio_from_path,
    save_audio_upload,
    save_image_from_path,
    save_image_upload,
)

ALLOWED_THEMES = frozenset({"romantic"})


class BirthdayValidationError(ValueError):
    """Raised when input data for a Birthday record is invalid."""


class BirthdayNotFoundError(LookupError):
    """Raised when a Birthday record cannot be found by slug."""


def generate_unique_slug(max_attempts: int = 10) -> str:
    """Generate a cryptographically secure, URL-safe unique slug token."""
    for _ in range(max_attempts):
        token = secrets.token_urlsafe(24)
        exists = db.session.scalar(select(Birthday.id).where(Birthday.slug == token))
        if exists is None:
            return token
    raise RuntimeError("Unable to generate a unique birthday slug after multiple attempts.")


def _parse_birthday_date(value: date | str | None) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise BirthdayValidationError(
            f"Invalid birthday_date '{value}'. Expected ISO format YYYY-MM-DD."
        ) from exc


def _resolve_source_path(raw_path: str, base_dir: Path | None) -> Path:
    path = Path(raw_path).expanduser()
    if not path.is_absolute() and base_dir is not None:
        path = base_dir / path
    return path.resolve()


def _validate_recipient_name(value: str | None) -> str:
    name = (value or "").strip()
    if not name:
        raise BirthdayValidationError("recipient_name is required and cannot be empty.")
    if len(name) > 100:
        raise BirthdayValidationError("recipient_name must be 100 characters or fewer.")
    return name


def _validate_theme(value: str | None) -> str:
    theme = (value or "romantic").strip().lower()
    if theme not in ALLOWED_THEMES:
        raise BirthdayValidationError(
            f"Unsupported theme '{theme}'. Available themes: {', '.join(sorted(ALLOWED_THEMES))}."
        )
    return theme


def _parse_music_time_seconds(value: float | int | str | None, field_label: str) -> float | None:
    """Parse seconds from float/int/string or MM:SS format into a non-negative float."""
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None

    try:
        if ":" in raw:
            parts = raw.split(":")
            if len(parts) != 2:
                raise ValueError("Expected MM:SS")
            minutes = int(parts[0])
            seconds = float(parts[1])
            if minutes < 0 or seconds < 0 or seconds >= 60:
                raise ValueError("Out of range")
            total = minutes * 60.0 + seconds
        else:
            total = float(raw)
    except ValueError as exc:
        raise BirthdayValidationError(
            f"Format waktu {field_label} tidak valid ('{raw}'). Gunakan detik atau MM:SS."
        ) from exc

    if total < 0:
        raise BirthdayValidationError(f"Waktu {field_label} tidak boleh negatif.")
    return round(total, 2)


def _validate_music_segment(
    start_raw: float | int | str | None,
    end_raw: float | int | str | None,
) -> tuple[float | None, float | None]:
    start_sec = _parse_music_time_seconds(start_raw, "mulai lagu")
    end_sec = _parse_music_time_seconds(end_raw, "selesai lagu")
    if end_sec is not None:
        effective_start = start_sec or 0.0
        if end_sec - effective_start < 1.0:
            raise BirthdayValidationError(
                "Waktu selesai lagu harus minimal 1 detik lebih besar dari waktu mulai."
            )
    return start_sec, end_sec


def _is_already_stored(path_str: str, upload_root: Path | None) -> bool:
    """Check whether a path is already a stored relative path under upload_root."""
    if upload_root is None:
        return False
    candidate = (upload_root / path_str).resolve()
    try:
        candidate.relative_to(upload_root.resolve())
    except ValueError:
        return False
    return candidate.is_file()


def get_active_birthday_by_slug(slug: str) -> Birthday | None:
    """Fetch an active Birthday and its ordered Photos by unique slug."""
    if not slug or len(slug) > 64:
        return None
    stmt = (
        select(Birthday)
        .options(selectinload(Birthday.photos))
        .where(Birthday.slug == slug, Birthday.is_active.is_(True))
    )
    return db.session.scalar(stmt)


def get_birthday_by_slug(slug: str) -> Birthday | None:
    """Fetch any Birthday (active or inactive) by slug for management commands."""
    stmt = (
        select(Birthday)
        .options(selectinload(Birthday.photos))
        .where(Birthday.slug == slug)
    )
    return db.session.scalar(stmt)


def list_birthdays() -> list[Birthday]:
    """Return all Birthday records ordered newest first."""
    stmt = (
        select(Birthday)
        .options(selectinload(Birthday.photos))
        .order_by(Birthday.created_at.desc())
    )
    return list(db.session.scalars(stmt).all())


def create_birthday(
    payload: dict[str, Any],
    *,
    upload_root: str | Path | None = None,
    source_base_dir: Path | None = None,
) -> Birthday:
    """Create a new Birthday record with optional optimized media and gallery photos."""
    recipient_name = _validate_recipient_name(payload.get("recipient_name"))
    birthday_date = _parse_birthday_date(payload.get("birthday_date"))
    theme = _validate_theme(payload.get("theme"))

    slug = payload.get("slug")
    if slug:
        slug = str(slug).strip()
        if db.session.scalar(select(Birthday.id).where(Birthday.slug == slug)) is not None:
            raise BirthdayValidationError(f"Slug '{slug}' already exists.")
    else:
        slug = generate_unique_slug()

    root_path = Path(upload_root).resolve() if upload_root else None

    cover_image_rel: str | None = None
    raw_cover = (payload.get("cover_image") or "").strip()
    if raw_cover:
        if _is_already_stored(raw_cover, root_path):
            cover_image_rel = raw_cover
        else:
            cover_src = _resolve_source_path(raw_cover, source_base_dir)
            cover_image_rel = save_image_from_path(
                cover_src, upload_root=upload_root, subdir="covers"
            )

    music_file_rel: str | None = None
    raw_music = (payload.get("music_file") or "").strip()
    if raw_music:
        if _is_already_stored(raw_music, root_path):
            music_file_rel = raw_music
        else:
            music_src = _resolve_source_path(raw_music, source_base_dir)
            music_file_rel = save_audio_from_path(
                music_src, upload_root=upload_root, subdir="audio"
            )

    birthday = Birthday(
        slug=slug,
        recipient_name=recipient_name,
        sender_name=(payload.get("sender_name") or "").strip() or None,
        birthday_date=birthday_date,
        greeting_title=(payload.get("greeting_title") or "").strip() or None,
        greeting_message=(payload.get("greeting_message") or "").strip() or None,
        letter_content=(payload.get("letter_content") or "").strip() or None,
        cover_image=cover_image_rel,
        music_file=music_file_rel,
        theme=theme,
        is_active=bool(payload.get("is_active", True)),
    )

    raw_photos = payload.get("photos") or []
    for idx, item in enumerate(raw_photos):
        if isinstance(item, str):
            raw_path = item.strip()
            caption = None
            sort_order = idx + 1
        elif isinstance(item, dict):
            raw_path = str(item.get("image_path") or item.get("path") or "").strip()
            caption = (item.get("caption") or "").strip() or None
            sort_order = int(item.get("sort_order", idx + 1))
        else:
            raise BirthdayValidationError(f"Invalid photo entry at index {idx}.")

        if not raw_path:
            raise BirthdayValidationError(f"Photo at index {idx} is missing an image path.")

        if _is_already_stored(raw_path, root_path):
            stored_rel = raw_path
        else:
            photo_src = _resolve_source_path(raw_path, source_base_dir)
            stored_rel = save_image_from_path(
                photo_src, upload_root=upload_root, subdir="photos"
            )

        birthday.photos.append(
            Photo(image_path=stored_rel, caption=caption, sort_order=sort_order)
        )

    db.session.add(birthday)
    db.session.commit()
    return birthday


def update_birthday(
    slug: str,
    payload: dict[str, Any],
    *,
    upload_root: str | Path | None = None,
    source_base_dir: Path | None = None,
) -> Birthday:
    """Update an existing Birthday record identified by its unique slug."""
    birthday = get_birthday_by_slug(slug)
    if birthday is None:
        raise BirthdayNotFoundError(f"Birthday with slug '{slug}' was not found.")

    root_path = Path(upload_root).resolve() if upload_root else None

    if "recipient_name" in payload:
        birthday.recipient_name = _validate_recipient_name(payload["recipient_name"])
    if "sender_name" in payload:
        birthday.sender_name = (payload["sender_name"] or "").strip() or None
    if "birthday_date" in payload:
        birthday.birthday_date = _parse_birthday_date(payload["birthday_date"])
    if "greeting_title" in payload:
        birthday.greeting_title = (payload["greeting_title"] or "").strip() or None
    if "greeting_message" in payload:
        birthday.greeting_message = (payload["greeting_message"] or "").strip() or None
    if "letter_content" in payload:
        birthday.letter_content = (payload["letter_content"] or "").strip() or None
    if "theme" in payload:
        birthday.theme = _validate_theme(payload["theme"])
    if "is_active" in payload:
        birthday.is_active = bool(payload["is_active"])

    if "cover_image" in payload:
        raw_cover = (payload["cover_image"] or "").strip()
        if not raw_cover:
            birthday.cover_image = None
        elif _is_already_stored(raw_cover, root_path):
            birthday.cover_image = raw_cover
        else:
            cover_src = _resolve_source_path(raw_cover, source_base_dir)
            birthday.cover_image = save_image_from_path(
                cover_src, upload_root=upload_root, subdir="covers"
            )

    if "music_file" in payload:
        raw_music = (payload["music_file"] or "").strip()
        if not raw_music:
            birthday.music_file = None
        elif _is_already_stored(raw_music, root_path):
            birthday.music_file = raw_music
        else:
            music_src = _resolve_source_path(raw_music, source_base_dir)
            birthday.music_file = save_audio_from_path(
                music_src, upload_root=upload_root, subdir="audio"
            )

    if "photos" in payload:
        birthday.photos.clear()
        for idx, item in enumerate(payload["photos"] or []):
            if isinstance(item, str):
                raw_path = item.strip()
                caption = None
                sort_order = idx + 1
            elif isinstance(item, dict):
                raw_path = str(item.get("image_path") or item.get("path") or "").strip()
                caption = (item.get("caption") or "").strip() or None
                sort_order = int(item.get("sort_order", idx + 1))
            else:
                raise BirthdayValidationError(f"Invalid photo entry at index {idx}.")

            if not raw_path:
                raise BirthdayValidationError(f"Photo at index {idx} is missing an image path.")

            if _is_already_stored(raw_path, root_path):
                stored_rel = raw_path
            else:
                photo_src = _resolve_source_path(raw_path, source_base_dir)
                stored_rel = save_image_from_path(
                    photo_src, upload_root=upload_root, subdir="photos"
                )

            birthday.photos.append(
                Photo(image_path=stored_rel, caption=caption, sort_order=sort_order)
            )

    db.session.commit()
    return birthday


def set_birthday_active(slug: str, is_active: bool) -> Birthday:
    """Activate or deactivate a Birthday page by slug."""
    birthday = get_birthday_by_slug(slug)
    if birthday is None:
        raise BirthdayNotFoundError(f"Birthday with slug '{slug}' was not found.")
    birthday.is_active = bool(is_active)
    db.session.commit()
    return birthday


def delete_birthday(slug: str, *, upload_root: str | Path | None = None) -> None:
    """Delete a Birthday record, its cascaded Photos, and any associated media files."""
    birthday = get_birthday_by_slug(slug)
    if birthday is None:
        raise BirthdayNotFoundError(f"Birthday with slug '{slug}' was not found.")

    media_paths: list[str] = []
    if birthday.cover_image:
        media_paths.append(birthday.cover_image)
    if birthday.music_file:
        media_paths.append(birthday.music_file)
    for photo in birthday.photos:
        if photo.image_path:
            media_paths.append(photo.image_path)

    db.session.delete(birthday)
    db.session.commit()

    for rel in media_paths:
        delete_media_file(rel, upload_root=upload_root)


def save_birthday_from_studio(
    *,
    slug: str | None,
    form_data: dict[str, Any],
    cover_upload=None,
    cover_crop_raw: str | dict[str, Any] | None = None,
    remove_cover: bool = False,
    music_upload=None,
    remove_music: bool = False,
    existing_photos_spec: list[dict[str, Any]] | None = None,
    new_photo_uploads: list[tuple[Any, str, str | dict[str, Any] | None]] | None = None,
    upload_root: str | Path | None = None,
) -> Birthday:
    """Create or update a Birthday page from the private /studio multipart form."""
    recipient_name = _validate_recipient_name(form_data.get("recipient_name"))
    birthday_date = _parse_birthday_date(form_data.get("birthday_date"))
    theme = _validate_theme(form_data.get("theme"))
    music_start_sec, music_end_sec = _validate_music_segment(
        form_data.get("music_start_sec"),
        form_data.get("music_end_sec"),
    )
    cover_crop = parse_crop_box(cover_crop_raw)

    is_new = slug is None
    if is_new:
        birthday = Birthday(
            slug=generate_unique_slug(),
            recipient_name=recipient_name,
            theme=theme,
            is_active=True,
        )
    else:
        birthday = get_birthday_by_slug(slug)
        if birthday is None:
            raise BirthdayNotFoundError(f"Birthday with slug '{slug}' was not found.")

    birthday.recipient_name = recipient_name
    birthday.sender_name = (form_data.get("sender_name") or "").strip() or None
    birthday.birthday_date = birthday_date
    birthday.greeting_title = (form_data.get("greeting_title") or "").strip() or None
    birthday.greeting_message = (form_data.get("greeting_message") or "").strip() or None
    birthday.letter_content = (form_data.get("letter_content") or "").strip() or None
    birthday.theme = theme
    birthday.is_active = bool(form_data.get("is_active", True))

    obsolete_files: list[str] = []

    # Cover image (new upload, re-crop existing, or remove)
    if cover_upload and getattr(cover_upload, "filename", ""):
        new_cover = save_image_upload(
            cover_upload, upload_root=upload_root, subdir="covers", crop_box=cover_crop
        )
        if birthday.cover_image:
            obsolete_files.append(birthday.cover_image)
        birthday.cover_image = new_cover
    elif remove_cover and birthday.cover_image:
        obsolete_files.append(birthday.cover_image)
        birthday.cover_image = None
    elif cover_crop is not None and birthday.cover_image:
        cropped_cover = crop_existing_image(
            birthday.cover_image, cover_crop, upload_root=upload_root, subdir="covers"
        )
        obsolete_files.append(birthday.cover_image)
        birthday.cover_image = cropped_cover

    # Background music + non-destructive playback segment
    if music_upload and getattr(music_upload, "filename", ""):
        new_music = save_audio_upload(music_upload, upload_root=upload_root, subdir="audio")
        if birthday.music_file:
            obsolete_files.append(birthday.music_file)
        birthday.music_file = new_music
        birthday.music_start_sec = music_start_sec
        birthday.music_end_sec = music_end_sec
    elif remove_music and birthday.music_file:
        obsolete_files.append(birthday.music_file)
        birthday.music_file = None
        birthday.music_start_sec = None
        birthday.music_end_sec = None
    elif birthday.music_file:
        birthday.music_start_sec = music_start_sec
        birthday.music_end_sec = music_end_sec
    else:
        birthday.music_start_sec = None
        birthday.music_end_sec = None

    # Update existing photos (caption, sort_order, re-crop, deletions)
    next_order = 1
    if not is_new and existing_photos_spec is not None:
        spec_by_id = {int(item["id"]): item for item in existing_photos_spec}
        kept_photos: list[Photo] = []
        for photo in list(birthday.photos):
            spec = spec_by_id.get(photo.id)
            if spec is None or spec.get("delete"):
                obsolete_files.append(photo.image_path)
                birthday.photos.remove(photo)
            else:
                photo.caption = (spec.get("caption") or "").strip() or None
                photo.sort_order = int(spec.get("sort_order", 0))
                photo_crop = parse_crop_box(spec.get("crop"))
                if photo_crop is not None:
                    new_rel = crop_existing_image(
                        photo.image_path, photo_crop, upload_root=upload_root, subdir="photos"
                    )
                    obsolete_files.append(photo.image_path)
                    photo.image_path = new_rel
                kept_photos.append(photo)
        if kept_photos:
            kept_photos.sort(key=lambda p: (p.sort_order, p.id))
            for idx, photo in enumerate(kept_photos, start=1):
                photo.sort_order = idx
            next_order = len(kept_photos) + 1

    # Append newly uploaded gallery photos (with optional per-photo crop)
    for item in new_photo_uploads or []:
        if len(item) == 3:
            file_storage, caption, crop_raw = item
        else:
            file_storage, caption = item
            crop_raw = None
        if not file_storage or not getattr(file_storage, "filename", ""):
            continue
        crop_box = parse_crop_box(crop_raw)
        stored_rel = save_image_upload(
            file_storage, upload_root=upload_root, subdir="photos", crop_box=crop_box
        )
        birthday.photos.append(
            Photo(
                image_path=stored_rel,
                caption=(caption or "").strip() or None,
                sort_order=next_order,
            )
        )
        next_order += 1

    if is_new:
        db.session.add(birthday)

    db.session.commit()

    for rel in obsolete_files:
        delete_media_file(rel, upload_root=upload_root)

    return birthday
