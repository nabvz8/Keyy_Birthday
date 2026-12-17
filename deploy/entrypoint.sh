#!/bin/sh
set -eu

# Ensure persistent media directory exists on mounted volume
mkdir -p "${UPLOAD_FOLDER:-/var/data/uploads}"

# Apply any pending SQLite migrations automatically before serving traffic
flask db upgrade

exec gunicorn --config gunicorn.conf.py run:app
