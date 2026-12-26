"""Configuration, read from the environment or backend/.env."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / '.env')

# Values that have been public in this repository and so must never sign a login.
KNOWN_KEYS = {'your-secret-key-change-in-production', 'replace-with-strong-secret'}


def _int(name, default):
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        raise SystemExit(f'{name} must be a whole number.')


def _secret_key():
    key = (os.environ.get('SECRET_KEY') or '').strip()
    if key:
        if key in KNOWN_KEYS or len(key) < 32:
            raise SystemExit(
                'SECRET_KEY is a known example value or shorter than 32 characters. '
                'Generate one with: python -c "import secrets; print(secrets.token_hex(32))"')
        return key
    path = BASE / 'instance' / 'secret_key'
    path.parent.mkdir(exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return path.read_text().strip()


SECRET_KEY = _secret_key()
MONGO_URI = os.environ.get('MONGO_URI') or 'mongodb://localhost:27017/lune_db'
MONGO_DB = os.environ.get('MONGO_DB') or 'lune_db'
JWT_HOURS = _int('JWT_EXPIRATION_HOURS', 24)
HOST = os.environ.get('HOST') or '127.0.0.1'
PORT = _int('PORT', 5000)
DEBUG = os.environ.get('FLASK_DEBUG') == '1'
APP_URL = (os.environ.get('APP_URL') or f'http://127.0.0.1:{PORT}').rstrip('/')
ALLOWED_ORIGINS = [o.strip() for o in (os.environ.get('ALLOWED_ORIGINS') or '').split(',') if o.strip()]
TRUSTED_PROXIES = _int('TRUSTED_PROXIES', 0)

SMTP_HOST = os.environ.get('SMTP_HOST') or ''
SMTP_PORT = _int('SMTP_PORT', 587)
SMTP_USER = os.environ.get('SMTP_USER') or ''
SMTP_PASSWORD = os.environ.get('SMTP_PASSWORD') or ''
if SMTP_HOST == 'smtp.gmail.com':  # Google shows app passwords in groups of four
    SMTP_PASSWORD = SMTP_PASSWORD.replace(' ', '')
SMTP_FROM = os.environ.get('SMTP_FROM') or SMTP_USER
EMAIL_ENABLED = bool(SMTP_HOST and SMTP_FROM)
