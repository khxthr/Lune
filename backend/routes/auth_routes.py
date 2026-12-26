import hashlib
import logging
import re
import secrets
import threading
from datetime import timedelta

from flask import Blueprint, g, request
from pymongo.errors import DuplicateKeyError

from config import settings
from config.db import db
from middleware.auth_middleware import (check_new_password, hash_password, limit, login_required,
                                        make_token, password_matches)
from utils import mailer
from utils.http import ApiError, body, now, text

bp = Blueprint('auth', __name__, url_prefix='/api')


def _email(data):
    email = text(data.get('email'), 254).lower()
    if not re.fullmatch(r'[^@\s|]+@[^@\s|]+\.[^@\s|]+', email):
        raise ApiError('Enter a valid email address.')
    return email


def _session(user, status=200):
    return {'token': make_token(user), 'user': {'email': user['email']}}, status


@bp.post('/signup')
def signup():
    data = body()
    email, password = _email(data), check_new_password(data.get('password'))
    limit('signup', request.remote_addr, 20)
    user = {'email': email, 'password': hash_password(password), 'token_version': 0, 'created_at': now()}
    try:
        user['_id'] = db.users.insert_one(user).inserted_id
    except DuplicateKeyError:
        raise ApiError('An account with this email already exists. Log in instead.', 409)
    return _session(user, 201)


@bp.post('/login')
def login():
    data = body()
    email, password = _email(data), data.get('password')
    limit('login', f'{email}|{request.remote_addr}', 10)
    user = db.users.find_one({'email': email})
    if not password_matches(password if isinstance(password, str) else '', user):
        raise ApiError('The email or password is incorrect.', 401)
    return _session(user)


@bp.get('/me')
@login_required
def me():
    return {'email': g.email}


@bp.post('/change-password')
@login_required
def change_password():
    data = body()
    limit('change', g.email, 10)
    current = data.get('current')
    if not password_matches(current if isinstance(current, str) else '', g.user):
        raise ApiError('Your current password is incorrect.', 403)
    new = check_new_password(data.get('password'))
    db.users.update_one({'_id': g.user['_id']},
                        {'$set': {'password': hash_password(new)}, '$inc': {'token_version': 1}})
    return _session(db.users.find_one({'_id': g.user['_id']}))


@bp.post('/forgot-password')
def forgot_password():
    if not settings.EMAIL_ENABLED:
        raise ApiError('Password reset by email is not set up on this server.', 503)
    email = _email(body())
    limit('forgot', email, 3)
    limit('forgot-ip', request.remote_addr, 20)
    if db.users.find_one({'email': email}):
        token = secrets.token_urlsafe(32)
        db.resets.delete_many({'email': email})
        db.resets.insert_one({'_id': hashlib.sha256(token.encode()).hexdigest(), 'email': email,
                              'expires_at': now() + timedelta(minutes=30)})
        threading.Thread(target=_send_reset, args=(email, token), daemon=True).start()
    # The same answer either way, so this cannot be used to find out who has an account.
    return {'message': 'If an account uses this email, a reset link is on its way. It works for 30 minutes.'}


def _send_reset(email, token):
    try:
        mailer.send(email, 'Reset your Lune password',
                    'Someone asked to reset the password for your Lune account.\n\n'
                    f'Choose a new password here:\n{settings.APP_URL}/app.html#/reset/{token}\n\n'
                    'The link works once, for 30 minutes. If this was not you, ignore this email. '
                    'Your password has not changed.')
    except Exception:
        logging.getLogger('lune').exception('Could not send a password reset email')


@bp.post('/reset-password')
def reset_password():
    data = body()
    limit('reset', request.remote_addr, 20)
    password = check_new_password(data.get('password'))
    row = db.resets.find_one_and_delete({
        '_id': hashlib.sha256(text(data.get('token')).encode()).hexdigest(),
        'expires_at': {'$gt': now()}})
    if not row:
        raise ApiError('This reset link has expired or was already used. Ask for a new one.')
    db.users.update_one({'email': row['email']},
                        {'$set': {'password': hash_password(password)}, '$inc': {'token_version': 1}})
    return {'message': 'Password changed. Log in with your new password.'}
