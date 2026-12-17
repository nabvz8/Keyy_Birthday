"""Media validation, optimization (Pillow WebP), and safe storage service."""

from __future__ import annotations

import io
import json
import mimetypes
import secrets
import shutil
from pathlib import Path
from typing import Any

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

ALLOWED_IMAGE_EXTENSIONS = frozenset({"jpg", "jpeg", "png", "webp", "gif"})
ALLOWED_IMAGE_MIMES = frozenset({"image/jpeg", "image/png", "image/webp", "image/gif"})
ALLOWED_PILLOW_FORMATS = frozenset({"JPEG", "PNG", "WEBP", "GIF"})

ALLOWED_AUDIO_EXTENSIONS = frozenset({"mp3", "ogg", "wav", "m4a"})
ALLOWED_AUDIO_MIMES = frozenset(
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


class MediaValidationError(ValueError):
    """Raised when an uploaded/imported media file fails validation."""


def _get_config_value(key: str, default):
    try:
        return current_app.config.get(key, default)
    except RuntimeError:
        return default


def _build_safe_name(original_name: str, extension: str) -> str:
    """Create a collision-resistant secure filename with the given extension."""
    stem = Path(original_name).stem
    cleaned_stem = secure_filename(stem)[:40] or "media"
    suffix = secrets.token_hex(6)
    ext = extension.lstrip(".").lower()
    return f"{cleaned_stem}_{suffix}.{ext}"


def _validate_audio_header(header: bytes, ext: str) -> bool:
    """Inspect initial bytes to ensure the payload matches a known audio container."""
    if len(header) < 4:
        return False
    if ext == "wav":
        return header[:4] == b"RIFF" and header[8:12] == b"WAVE"
    if ext == "ogg":
        return header[:4] == b"OggS"
    if ext == "mp3":
        # ID3 tag or MPEG frame sync
        return header[:3] == b"ID3" or (header[0] == 0xFF and (header[1] & 0xE0) == 0xE0)
    if ext == "m4a":
        return len(header) >= 8 and header[4:8] == b"ftyp"
    return False


def _validate_audio_magic(file_path: Path, ext: str) -> bool:
    """Read initial bytes from disk and validate audio header."""
    with file_path.open("rb") as fh:
        header = fh.read(16)
    return _validate_audio_header(header, ext)


def parse_crop_box(raw_crop: str | dict[str, Any] | None) -> dict[str, float] | None:
    """Parse and validate a normalized crop box dict {x, y, width, height} in [0..1]."""
    if raw_crop is None:
        return None
    if isinstance(raw_crop, str):
        stripped = raw_crop.strip()
        if not stripped:
            return None
        try:
            data = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise MediaValidationError("Data koordinat crop foto tidak valid.") from exc
    elif isinstance(raw_crop, dict):
        data = raw_crop
    else:
        raise MediaValidationError("Format koordinat crop foto tidak valid.")

    if not isinstance(data, dict):
        raise MediaValidationError("Data koordinat crop foto harus berupa objek.")

    try:
        x = float(data["x"])
        y = float(data["y"])
        width = float(data["width"])
        height = float(data["height"])
    except (KeyError, TypeError, ValueError) as exc:
        raise MediaValidationError("Koordinat crop foto tidak lengkap.") from exc

    if width <= 0 or height <= 0 or x < 0 or y < 0 or x >= 1 or y >= 1:
        raise MediaValidationError("Koordinat crop foto berada di luar batas gambar.")

    # Clamp slightly overlapping floats from rounding
    width = min(width, 1.0 - x)
    height = min(height, 1.0 - y)
    if width <= 0.01 or height <= 0.01:
        raise MediaValidationError("Area crop foto terlalu kecil.")

    return {"x": x, "y": y, "width": width, "height": height}


def _optimize_and_save_webp(
    raw_bytes: bytes,
    original_name: str,
    *,
    upload_root: str | Path | None = None,
    subdir: str = "photos",
    max_dimension: int | None = None,
    webp_quality: int | None = None,
    crop_box: dict[str, float] | None = None,
) -> str:
    """Verify raw image bytes via Pillow, optionally crop, resize, and persist as WebP."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as verify_img:
            fmt = (verify_img.format or "").upper()
            if fmt not in ALLOWED_PILLOW_FORMATS:
                raise MediaValidationError(
                    f"Unsupported image content format: {fmt or 'unknown'}"
                )
            verify_img.verify()
    except MediaValidationError:
        raise
    except (UnidentifiedImageError, OSError) as exc:
        raise MediaValidationError(f"Invalid or corrupted image file: {original_name}") from exc

    target_root = Path(
        upload_root or _get_config_value("UPLOAD_FOLDER", "app/static/uploads")
    ).resolve()
    safe_subdir = secure_filename(subdir) or "photos"
    dest_dir = target_root / safe_subdir
    dest_dir.mkdir(parents=True, exist_ok=True)

    max_dim = max_dimension or _get_config_value("IMAGE_MAX_DIMENSION", 1600)
    quality = webp_quality or _get_config_value("IMAGE_WEBP_QUALITY", 85)

    filename = _build_safe_name(original_name, "webp")
    dest_path = dest_dir / filename

    with Image.open(io.BytesIO(raw_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if crop_box is not None:
            img_w, img_h = img.size
            left = max(0, min(img_w - 1, round(crop_box["x"] * img_w)))
            top = max(0, min(img_h - 1, round(crop_box["y"] * img_h)))
            right = max(left + 1, min(img_w, round((crop_box["x"] + crop_box["width"]) * img_w)))
            bottom = max(top + 1, min(img_h, round((crop_box["y"] + crop_box["height"]) * img_h)))
            img = img.crop((left, top, right, bottom))

        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            img = img.convert("RGBA")
        else:
            img = img.convert("RGB")
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        img.save(dest_path, format="WEBP", quality=quality, method=6)

    return f"{safe_subdir}/{filename}"


def save_image_from_path(
    source_path: str | Path,
    upload_root: str | Path | None = None,
    subdir: str = "photos",
    max_size_mb: int | None = None,
    max_dimension: int | None = None,
    webp_quality: int | None = None,
) -> str:
    """Validate an image file on disk, optimize it to WebP using Pillow, and store it safely."""
    src = Path(source_path).expanduser().resolve()
    if not src.is_file():
        raise MediaValidationError(f"Image file not found: {source_path}")

    ext = src.suffix.lstrip(".").lower()
    allowed_exts = _get_config_value("ALLOWED_IMAGE_EXTENSIONS", ALLOWED_IMAGE_EXTENSIONS)
    if ext not in allowed_exts:
        raise MediaValidationError(
            f"Unsupported image extension '.{ext}'. Allowed: {', '.join(sorted(allowed_exts))}."
        )

    guessed_mime, _ = mimetypes.guess_type(src.name)
    allowed_mimes = _get_config_value("ALLOWED_IMAGE_MIMES", ALLOWED_IMAGE_MIMES)
    if guessed_mime and guessed_mime not in allowed_mimes:
        raise MediaValidationError(f"Unsupported image MIME type: {guessed_mime}")

    size_limit_mb = max_size_mb or _get_config_value("MAX_IMAGE_SIZE_MB", 10)
    file_size = src.stat().st_size
    if file_size == 0:
        raise MediaValidationError("Image file is empty.")
    if file_size > size_limit_mb * 1024 * 1024:
        raise MediaValidationError(
            f"Image exceeds maximum allowed size of {size_limit_mb} MB."
        )

    return _optimize_and_save_webp(
        src.read_bytes(),
        src.name,
        upload_root=upload_root,
        subdir=subdir,
        max_dimension=max_dimension,
        webp_quality=webp_quality,
    )


def save_image_upload(
    file_storage: FileStorage,
    upload_root: str | Path | None = None,
    subdir: str = "photos",
    max_size_mb: int | None = None,
    max_dimension: int | None = None,
    webp_quality: int | None = None,
    crop_box: dict[str, float] | None = None,
) -> str:
    """Validate a multipart uploaded image FileStorage, optionally crop, optimize to WebP, and save safely."""
    original_name = (file_storage.filename or "").strip()
    if not original_name:
        raise MediaValidationError("Uploaded image is missing a filename.")

    ext = Path(original_name).suffix.lstrip(".").lower()
    allowed_exts = _get_config_value("ALLOWED_IMAGE_EXTENSIONS", ALLOWED_IMAGE_EXTENSIONS)
    if ext not in allowed_exts:
        raise MediaValidationError(
            f"Format foto '.{ext}' tidak didukung. Gunakan: {', '.join(sorted(allowed_exts))}."
        )

    allowed_mimes = _get_config_value("ALLOWED_IMAGE_MIMES", ALLOWED_IMAGE_MIMES)
    declared_mime = (file_storage.mimetype or "").lower()
    if declared_mime and declared_mime != "application/octet-stream" and declared_mime not in allowed_mimes:
        raise MediaValidationError(f"Tipe MIME foto tidak didukung: {declared_mime}")

    size_limit_mb = max_size_mb or _get_config_value("MAX_IMAGE_SIZE_MB", 10)
    max_bytes = size_limit_mb * 1024 * 1024

    file_storage.stream.seek(0)
    raw_bytes = file_storage.stream.read(max_bytes + 1)
    if not raw_bytes:
        raise MediaValidationError("File foto kosong.")
    if len(raw_bytes) > max_bytes:
        raise MediaValidationError(
            f"Ukuran foto '{original_name}' melebihi batas maksimal {size_limit_mb} MB."
        )

    return _optimize_and_save_webp(
        raw_bytes,
        original_name,
        upload_root=upload_root,
        subdir=subdir,
        max_dimension=max_dimension,
        webp_quality=webp_quality,
        crop_box=crop_box,
    )


def crop_existing_image(
    relative_path: str,
    crop_box: dict[str, float],
    *,
    upload_root: str | Path | None = None,
    subdir: str | None = None,
) -> str:
    """Re-crop an already stored image safely into a new cache-busted WebP file."""
    root = Path(upload_root or _get_config_value("UPLOAD_FOLDER", "app/static/uploads")).resolve()
    src = (root / relative_path).resolve()
    try:
        src.relative_to(root)
    except ValueError as exc:
        raise MediaValidationError("Path foto tidak valid.") from exc

    if not src.is_file():
        raise MediaValidationError("File foto yang akan di-crop tidak ditemukan.")

    inferred_subdir = subdir or (Path(relative_path).parent.as_posix() or "photos")
    return _optimize_and_save_webp(
        src.read_bytes(),
        src.name,
        upload_root=root,
        subdir=inferred_subdir,
        crop_box=crop_box,
    )


def save_audio_from_path(
    source_path: str | Path,
    upload_root: str | Path | None = None,
    subdir: str = "audio",
    max_size_mb: int | None = None,
) -> str:
    """Validate an audio file on disk by extension, MIME type, magic header, and size."""
    src = Path(source_path).expanduser().resolve()
    if not src.is_file():
        raise MediaValidationError(f"Audio file not found: {source_path}")

    ext = src.suffix.lstrip(".").lower()
    allowed_exts = _get_config_value("ALLOWED_AUDIO_EXTENSIONS", ALLOWED_AUDIO_EXTENSIONS)
    if ext not in allowed_exts:
        raise MediaValidationError(
            f"Unsupported audio extension '.{ext}'. Allowed: {', '.join(sorted(allowed_exts))}."
        )

    guessed_mime, _ = mimetypes.guess_type(src.name)
    allowed_mimes = _get_config_value("ALLOWED_AUDIO_MIMES", ALLOWED_AUDIO_MIMES)
    if guessed_mime and guessed_mime not in allowed_mimes:
        raise MediaValidationError(f"Unsupported audio MIME type: {guessed_mime}")

    size_limit_mb = max_size_mb or _get_config_value("MAX_AUDIO_SIZE_MB", 20)
    file_size = src.stat().st_size
    if file_size == 0:
        raise MediaValidationError("Audio file is empty.")
    if file_size > size_limit_mb * 1024 * 1024:
        raise MediaValidationError(
            f"Audio exceeds maximum allowed size of {size_limit_mb} MB."
        )

    if not _validate_audio_magic(src, ext):
        raise MediaValidationError(f"File header does not match valid '{ext}' audio data.")

    target_root = Path(
        upload_root or _get_config_value("UPLOAD_FOLDER", "app/static/uploads")
    ).resolve()
    safe_subdir = secure_filename(subdir) or "audio"
    dest_dir = target_root / safe_subdir
    dest_dir.mkdir(parents=True, exist_ok=True)

    filename = _build_safe_name(src.name, ext)
    dest_path = dest_dir / filename
    shutil.copy2(src, dest_path)

    return f"{safe_subdir}/{filename}"


def save_audio_upload(
    file_storage: FileStorage,
    upload_root: str | Path | None = None,
    subdir: str = "audio",
    max_size_mb: int | None = None,
) -> str:
    """Validate a multipart uploaded audio FileStorage and persist it safely."""
    original_name = (file_storage.filename or "").strip()
    if not original_name:
        raise MediaValidationError("File audio tidak memiliki nama.")

    ext = Path(original_name).suffix.lstrip(".").lower()
    allowed_exts = _get_config_value("ALLOWED_AUDIO_EXTENSIONS", ALLOWED_AUDIO_EXTENSIONS)
    if ext not in allowed_exts:
        raise MediaValidationError(
            f"Format lagu '.{ext}' tidak didukung. Gunakan: {', '.join(sorted(allowed_exts))}."
        )

    allowed_mimes = _get_config_value("ALLOWED_AUDIO_MIMES", ALLOWED_AUDIO_MIMES)
    declared_mime = (file_storage.mimetype or "").lower()
    if declared_mime and declared_mime != "application/octet-stream" and declared_mime not in allowed_mimes:
        raise MediaValidationError(f"Tipe MIME audio tidak didukung: {declared_mime}")

    size_limit_mb = max_size_mb or _get_config_value("MAX_AUDIO_SIZE_MB", 20)
    max_bytes = size_limit_mb * 1024 * 1024

    file_storage.stream.seek(0)
    raw_bytes = file_storage.stream.read(max_bytes + 1)
    if not raw_bytes:
        raise MediaValidationError("File audio kosong.")
    if len(raw_bytes) > max_bytes:
        raise MediaValidationError(
            f"Ukuran lagu '{original_name}' melebihi batas maksimal {size_limit_mb} MB."
        )

    if not _validate_audio_header(raw_bytes[:16], ext):
        raise MediaValidationError(
            f"Isi file '{original_name}' tidak cocok dengan format audio '.{ext}' yang valid."
        )

    target_root = Path(
        upload_root or _get_config_value("UPLOAD_FOLDER", "app/static/uploads")
    ).resolve()
    safe_subdir = secure_filename(subdir) or "audio"
    dest_dir = target_root / safe_subdir
    dest_dir.mkdir(parents=True, exist_ok=True)

    filename = _build_safe_name(original_name, ext)
    dest_path = dest_dir / filename
    dest_path.write_bytes(raw_bytes)

    return f"{safe_subdir}/{filename}"


def delete_media_file(relative_path: str | None, upload_root: str | Path | None = None) -> bool:
    """Safely delete a media file contained within ``upload_root``."""
    if not relative_path:
        return False
    root = Path(upload_root or _get_config_value("UPLOAD_FOLDER", "app/static/uploads")).resolve()
    candidate = (root / relative_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return False
    if candidate.is_file():
        candidate.unlink()
        return True
    return False
