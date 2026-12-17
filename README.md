# Dearly — A Little Gift for You

**Dearly** is a personal, Romantic Minimalist birthday greeting website built with **Python Flask**, **SQLAlchemy**, **Flask-Migrate**, **SQLite**, **Jinja2**, **GSAP**, and **Canvas Confetti**. Each recipient opens their surprise directly through a unique, unguessable link—no login or registration required.

> *"A Little Gift for Someone Special."*

---

## Features

- **Opening Surprise**: Floating wax-seal digital envelope, floral accents, GSAP flap & card reveal, and smooth transition to the greeting page.
- **Birthday Hero**: Dynamic greeting title, message, subtle date stamp, optional cover portrait frame, animated birthday cake, floating ambient petals, and gentle confetti shower.
- **Memory Gallery**: Responsive Polaroid-style grid with varied angles, hover animations, Pillow-optimized WebP photos, `loading="lazy"`, and a touch/keyboard Lightbox modal.
- **Personal Letter**: Sealed envelope interaction that unfolds an ivory stationery letter with staggered GSAP paragraph reveals and a *Dancing Script* handwritten signature.
- **Make A Wish**: Interactive two-tier cake with three flickering candles, "Blow The Candle" gust + smoke wisp + pastel confetti celebration, and final wish message.
- **Background Music**: Never autoplays before user interaction; starts with a gentle fade-in on clicking *"Open Your Surprise"* and can be paused/resumed anytime via the floating toggle.
- **Privacy & Security**: Cryptographically secure `secrets.token_urlsafe(24)` links, `X-Robots-Tag: noindex, nofollow`, `Referrer-Policy: no-referrer`, neutral OpenGraph previews, custom 404 for invalid/inactive pages, strict media MIME/magic-byte validation, and Jinja2 autoescaping.

---

## Project Structure

```text
├── app/
│   ├── __init__.py          # Application factory, ProxyFix, security headers, WhiteNoise
│   ├── extensions.py        # SQLAlchemy & Flask-Migrate instances
│   ├── models.py            # Birthday & Photo models (1-to-Many + cascade delete)
│   ├── routes/
│   │   ├── __init__.py
│   │   └── birthday.py      # GET /, GET /birthday/<slug>, GET /media/<path>, GET /health
│   ├── services/
│   │   ├── birthday_service.py  # Token generation & Birthday/Photo CRUD
│   │   └── media_service.py     # MIME/size/Pillow validation & WebP optimization
│   ├── templates/
│   │   ├── base.html
│   │   ├── landing.html
│   │   ├── macros/illustrations.html
│   │   ├── errors/          # 404.html, 500.html
│   │   └── birthday/        # index.html + components/{opening,hero,gallery,letter,wish}.html
│   └── static/              # css/, js/, images/decorations/, audio/, uploads/
├── deploy/entrypoint.sh     # Container startup script (migrations + Gunicorn)
├── migrations/              # Alembic database migrations (Flask-Migrate)
├── tests/                   # Automated pytest suites (foundation, frontend, integration, production)
├── config.py                # Development, Testing, Production configurations
├── create_birthday.py       # Dual-mode CLI (--demo, --file, --update, --list, interactive)
├── gunicorn.conf.py         # Production Gunicorn WSGI configuration
├── render.yaml              # Render Blueprint (persistent disk + HTTPS)
├── Dockerfile               # Production container build
├── Procfile                 # PaaS web process definition
├── run.py                   # Local dev & WSGI entry point
├── requirements.txt
└── .env.example
```

---

## Local Setup (Windows PowerShell)

1. **Create and activate the virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Create `.env` from the example:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Generate a secret key and paste it into `.env`:
   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

4. **Apply database migrations:**
   ```powershell
   $env:FLASK_APP = "run.py"
   flask db upgrade
   ```

5. **Create a birthday page:**
   ```powershell
   # Quick realistic demo (WebP photos + soft melody)
   python create_birthday.py --demo

   # Or from your own JSON file (copy sample_birthday.example.json -> my_birthday.json)
   python create_birthday.py --file my_birthday.json

   # Or interactive terminal wizard
   python create_birthday.py
   ```

6. **Run the local server:**
   ```powershell
   python run.py
   ```

### Managing Existing Birthday Links

```powershell
python create_birthday.py --list
python create_birthday.py --update <slug> --file my_birthday.json
python create_birthday.py --deactivate <slug>
python create_birthday.py --activate <slug>
```

---

## Running Automated Tests

```powershell
pytest -v
```

---

## Production Deployment Guide

### Required Production Environment Variables

| Variable | Example Value | Notes |
|---|---|---|
| `FLASK_ENV` | `production` | Enables strict `SECRET_KEY` check, `ProxyFix`, HSTS, secure cookies |
| `FLASK_APP` | `run.py` | Required for `flask db upgrade` |
| `SECRET_KEY` | *(64-char hex)* | Required; app refuses to boot in production with default/empty secret |
| `DATABASE_URL` | `sqlite:////var/data/dearly.db` | Point to a **persistent disk** path |
| `UPLOAD_FOLDER` | `/var/data/uploads` | Point to the same **persistent disk** so uploaded photos & audio survive redeploys |
| `APP_BASE_URL` | `https://dearly.yourdomain.com` | Used by `create_birthday.py` when printing the shareable link |
| `TRUST_PROXY_COUNT` | `1` | Number of reverse proxies (Render, Railway, Cloudflare, Nginx) |
| `ENFORCE_HTTPS` | `true` | Forces HTTP → HTTPS 301 redirect (keeps `/health` open for internal probes) |

---

### Option 1 — Render (Recommended, Zero-Config Blueprint)

1. Push this repository to GitHub (private repo recommended).
2. In Render, choose **New → Blueprint** and connect the repository; `render.yaml` automatically provisions:
   - Python web service running `flask db upgrade && gunicorn --config gunicorn.conf.py run:app`
   - 1 GB persistent disk mounted at `/var/data` (stores `dearly.db` and `uploads/`)
   - Auto-generated `SECRET_KEY` and `/health` check
   - Automatic HTTPS via Let's Encrypt
3. Update `APP_BASE_URL` in Render's Environment tab to your domain (or `.onrender.com` URL).
4. Open the Render Shell (or upload your JSON & media via SCP/Shell) and run:
   ```bash
   python create_birthday.py --file my_birthday.json
   ```

---

### Option 2 — Railway or Docker

1. Deploy directly from GitHub using the included `Dockerfile` (or `Procfile`).
2. Attach a **Persistent Volume** mounted at `/var/data`.
3. Set the production environment variables listed above (`SECRET_KEY`, `APP_BASE_URL`, `DATABASE_URL=sqlite:////var/data/dearly.db`, `UPLOAD_FOLDER=/var/data/uploads`, `FLASK_ENV=production`, `ENFORCE_HTTPS=true`).
4. Attach your custom domain (Railway provides automatic TLS/HTTPS).

---

### Option 3 — Linux VPS (Gunicorn + Nginx + Let's Encrypt HTTPS)

1. Clone the repo into `/opt/dearly`, create a persistent data directory `/var/data/dearly/uploads`, set up `.venv`, install `requirements.txt`, and configure `.env` with `FLASK_ENV=production`.
2. Run migrations and seed your birthday page:
   ```bash
   cd /opt/dearly
   source .venv/bin/activate
   flask db upgrade
   python create_birthday.py --file my_birthday.json
   ```
3. Run Gunicorn via `systemd` (`ExecStart=/opt/dearly/.venv/bin/gunicorn --config gunicorn.conf.py run:app`, binding `127.0.0.1:8000`).
4. Proxy with Nginx (`proxy_pass http://127.0.0.1:8000;`, forwarding `X-Forwarded-For`, `X-Forwarded-Proto`, and `Host`) and enable HTTPS with `certbot --nginx -d dearly.yourdomain.com`.

---

### Option 4 — PythonAnywhere

1. Upload/clone the repository, create a virtualenv, install `requirements.txt`, set `.env` with `FLASK_ENV=production`, `DATABASE_URL`, and `UPLOAD_FOLDER`.
2. In your PythonAnywhere WSGI file:
   ```python
   import sys
   sys.path.insert(0, "/home/yourusername/dearly")
   from run import app as application
   ```
3. Enable **Force HTTPS** in the PythonAnywhere Web tab.

---

### Backup Checklist

Because both the SQLite database and uploaded media live under `/var/data/` (or `instance/` + `app/static/uploads/` locally), backing up your entire personal archive only requires copying two paths:
- `dearly.db`
- `uploads/`
