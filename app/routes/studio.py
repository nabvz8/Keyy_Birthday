"""Private /studio editor routes for managing Dearly birthday greeting pages.

Completely decoupled from public greeting pages (no links from / or /birthday/<slug>).
Protected by STUDIO_PASSWORD from .env, session auth, rate limiting, and CSRF tokens.
"""

from __future__ import annotations

import hmac
import secrets
import time
from collections import defaultdict
from functools import wraps

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.services.birthday_service import (
    BirthdayNotFoundError,
    BirthdayValidationError,
    delete_birthday,
    get_birthday_by_slug,
    list_birthdays,
    save_birthday_from_studio,
    set_birthday_active,
)
from app.services.media_service import MediaValidationError

studio_bp = Blueprint("studio", __name__, url_prefix="/studio")

# Lightweight per-IP login failure tracking (timestamps in seconds)
_FAILED_LOGINS: dict[str, list[float]] = defaultdict(list)


def _studio_password() -> str:
    return (current_app.config.get("STUDIO_PASSWORD") or "").strip()


def _studio_enabled() -> bool:
    if _studio_password():
        return True
    # Never expose an unprotected /studio in production
    return bool(current_app.debug)


def _client_key() -> str:
    return (request.remote_addr or "unknown").strip()


def _is_rate_limited() -> bool:
    now = time.monotonic()
    window = int(current_app.config.get("STUDIO_LOCKOUT_SECONDS", 300))
    max_attempts = int(current_app.config.get("STUDIO_MAX_LOGIN_ATTEMPTS", 5))
    key = _client_key()
    recent = [ts for ts in _FAILED_LOGINS.get(key, []) if now - ts < window]
    _FAILED_LOGINS[key] = recent
    return len(recent) >= max_attempts


def _record_failed_login() -> None:
    _FAILED_LOGINS[_client_key()].append(time.monotonic())


def _clear_failed_logins() -> None:
    _FAILED_LOGINS.pop(_client_key(), None)


def _get_csrf_token() -> str:
    token = session.get("_studio_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_studio_csrf"] = token
    return token


def _verify_csrf() -> bool:
    expected = session.get("_studio_csrf") or ""
    submitted = request.form.get("csrf_token") or ""
    return bool(expected) and hmac.compare_digest(expected, submitted)


@studio_bp.before_request
def _guard_studio_availability():
    if not _studio_enabled():
        abort(404)


@studio_bp.after_request
def _add_private_headers(response):
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Cache-Control"] = "no-store"
    return response


@studio_bp.context_processor
def _inject_studio_context():
    return {
        "csrf_token": _get_csrf_token,
        "studio_authenticated": bool(session.get("studio_auth")),
    }


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("studio_auth"):
            return redirect(url_for("studio.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def _require_csrf_or_abort() -> None:
    if not _verify_csrf():
        abort(400, description="Invalid or missing CSRF token.")


def _parse_studio_form_payload():
    form_data = {
        "recipient_name": request.form.get("recipient_name", ""),
        "sender_name": request.form.get("sender_name", ""),
        "birthday_date": request.form.get("birthday_date", ""),
        "greeting_title": request.form.get("greeting_title", ""),
        "greeting_message": request.form.get("greeting_message", ""),
        "letter_content": request.form.get("letter_content", ""),
        "music_start_sec": request.form.get("music_start_sec", ""),
        "music_end_sec": request.form.get("music_end_sec", ""),
        "theme": request.form.get("theme", "romantic"),
        "is_active": request.form.get("is_active") == "on",
    }

    # Existing photos submitted in desired order
    existing_ids = request.form.getlist("existing_photo_id")
    existing_photos_spec = []
    for position, raw_id in enumerate(existing_ids, start=1):
        try:
            pid = int(raw_id)
        except ValueError:
            continue
        existing_photos_spec.append(
            {
                "id": pid,
                "caption": request.form.get(f"existing_caption_{pid}", ""),
                "sort_order": position,
                "delete": request.form.get(f"delete_photo_{pid}") == "1",
                "crop": request.form.get(f"existing_crop_{pid}", ""),
            }
        )

    # Newly uploaded gallery photos + matching captions & optional crops
    uploaded_files = request.files.getlist("new_photos")
    uploaded_captions = request.form.getlist("new_photo_captions")
    uploaded_crops = request.form.getlist("new_photo_crops")
    new_photo_uploads = []
    for idx, f in enumerate(uploaded_files):
        if not f or not f.filename:
            continue
        cap = uploaded_captions[idx] if idx < len(uploaded_captions) else ""
        crop = uploaded_crops[idx] if idx < len(uploaded_crops) else ""
        new_photo_uploads.append((f, cap, crop))

    return (
        form_data,
        request.files.get("cover_image"),
        request.form.get("cover_crop", ""),
        request.form.get("remove_cover") == "1",
        request.files.get("music_file"),
        request.form.get("remove_music") == "1",
        existing_photos_spec,
        new_photo_uploads,
    )


@studio_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("studio_auth"):
        return redirect(url_for("studio.dashboard"))

    configured_pw = _studio_password()
    if request.method == "POST":
        _require_csrf_or_abort()

        if not configured_pw:
            flash("STUDIO_PASSWORD belum diatur di file .env.", "error")
            return render_template("studio/login.html", password_missing=True), 400

        if _is_rate_limited():
            flash("Terlalu banyak percobaan gagal. Coba lagi dalam beberapa menit.", "error")
            return render_template("studio/login.html", password_missing=False), 429

        entered = request.form.get("password", "")
        if hmac.compare_digest(entered, configured_pw):
            _clear_failed_logins()
            session.clear()
            session["studio_auth"] = True
            _get_csrf_token()
            next_url = request.args.get("next") or ""
            if next_url.startswith("/studio"):
                return redirect(next_url)
            return redirect(url_for("studio.dashboard"))

        _record_failed_login()
        flash("Passcode tidak cocok. Silakan coba lagi.", "error")
        return render_template("studio/login.html", password_missing=False), 401

    return render_template("studio/login.html", password_missing=not bool(configured_pw))


@studio_bp.post("/logout")
@login_required
def logout():
    _require_csrf_or_abort()
    session.clear()
    flash("Anda telah keluar dari Dearly Studio.", "info")
    return redirect(url_for("studio.login"))


@studio_bp.get("")
@studio_bp.get("/")
@login_required
def dashboard():
    birthdays = list_birthdays()
    base_url = request.url_root.rstrip("/")
    return render_template("studio/list.html", birthdays=birthdays, base_url=base_url)


@studio_bp.route("/new", methods=["GET", "POST"])
@login_required
def create_page():
    if request.method == "POST":
        _require_csrf_or_abort()
        (
            form_data,
            cover_upload,
            cover_crop_raw,
            remove_cover,
            music_upload,
            remove_music,
            _existing_spec,
            new_photo_uploads,
        ) = _parse_studio_form_payload()

        try:
            birthday = save_birthday_from_studio(
                slug=None,
                form_data=form_data,
                cover_upload=cover_upload,
                cover_crop_raw=cover_crop_raw,
                remove_cover=remove_cover,
                music_upload=music_upload,
                remove_music=remove_music,
                existing_photos_spec=None,
                new_photo_uploads=new_photo_uploads,
                upload_root=current_app.config["UPLOAD_FOLDER"],
            )
            flash(
                f"Halaman ulang tahun untuk {birthday.recipient_name} berhasil dibuat!",
                "success",
            )
            return redirect(url_for("studio.edit_page", slug=birthday.slug))
        except (BirthdayValidationError, MediaValidationError) as exc:
            flash(str(exc), "error")
            return (
                render_template(
                    "studio/form.html",
                    mode="create",
                    birthday=None,
                    form_values=form_data,
                    share_url=None,
                ),
                400,
            )

    return render_template(
        "studio/form.html",
        mode="create",
        birthday=None,
        form_values={"is_active": True, "theme": "romantic"},
        share_url=None,
    )


@studio_bp.route("/<slug>/edit", methods=["GET", "POST"])
@login_required
def edit_page(slug: str):
    birthday = get_birthday_by_slug(slug)
    if birthday is None:
        abort(404)

    share_url = f"{request.url_root.rstrip('/')}{url_for('birthday.show_birthday', slug=birthday.slug)}"

    if request.method == "POST":
        _require_csrf_or_abort()
        (
            form_data,
            cover_upload,
            cover_crop_raw,
            remove_cover,
            music_upload,
            remove_music,
            existing_photos_spec,
            new_photo_uploads,
        ) = _parse_studio_form_payload()

        try:
            updated = save_birthday_from_studio(
                slug=slug,
                form_data=form_data,
                cover_upload=cover_upload,
                cover_crop_raw=cover_crop_raw,
                remove_cover=remove_cover,
                music_upload=music_upload,
                remove_music=remove_music,
                existing_photos_spec=existing_photos_spec,
                new_photo_uploads=new_photo_uploads,
                upload_root=current_app.config["UPLOAD_FOLDER"],
            )
            flash(
                f"Perubahan untuk {updated.recipient_name} berhasil disimpan.",
                "success",
            )
            return redirect(url_for("studio.edit_page", slug=updated.slug))
        except (BirthdayValidationError, BirthdayNotFoundError, MediaValidationError) as exc:
            flash(str(exc), "error")
            return (
                render_template(
                    "studio/form.html",
                    mode="edit",
                    birthday=birthday,
                    form_values=form_data,
                    share_url=share_url,
                ),
                400,
            )

    form_values = {
        "recipient_name": birthday.recipient_name,
        "sender_name": birthday.sender_name or "",
        "birthday_date": birthday.birthday_date.isoformat() if birthday.birthday_date else "",
        "greeting_title": birthday.greeting_title or "",
        "greeting_message": birthday.greeting_message or "",
        "letter_content": birthday.letter_content or "",
        "music_start_sec": birthday.music_start_sec if birthday.music_start_sec is not None else "",
        "music_end_sec": birthday.music_end_sec if birthday.music_end_sec is not None else "",
        "theme": birthday.theme,
        "is_active": birthday.is_active,
    }
    return render_template(
        "studio/form.html",
        mode="edit",
        birthday=birthday,
        form_values=form_values,
        share_url=share_url,
    )


@studio_bp.post("/<slug>/toggle")
@login_required
def toggle_page(slug: str):
    _require_csrf_or_abort()
    birthday = get_birthday_by_slug(slug)
    if birthday is None:
        abort(404)
    updated = set_birthday_active(slug, not birthday.is_active)
    status_text = "diaktifkan" if updated.is_active else "dinonaktifkan (kembali 404)"
    flash(f"Halaman {updated.recipient_name} berhasil {status_text}.", "info")
    return redirect(url_for("studio.dashboard"))


@studio_bp.post("/<slug>/delete")
@login_required
def delete_page(slug: str):
    _require_csrf_or_abort()
    birthday = get_birthday_by_slug(slug)
    if birthday is None:
        abort(404)
    name = birthday.recipient_name
    delete_birthday(slug, upload_root=current_app.config["UPLOAD_FOLDER"])
    flash(f"Halaman {name} beserta seluruh file medianya telah dihapus.", "info")
    return redirect(url_for("studio.dashboard"))
