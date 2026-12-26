"""Passwords, login tokens and the login_required decorator."""
import hashlib
import secrets
import time
from datetime import timedelta
from functools import wraps

import bcrypt
import jwt
from flask import g, request
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from config import settings
from config.db import db
from utils.http import ApiError, now, object_id


def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


_DUMMY = hash_password('not a real password')


def password_matches(password, user):
    """Takes the same time whether or not the account exists."""
    raw = password.encode()[:72]
    ok = bcrypt.checkpw(raw, (user or {}).get('password', _DUMMY).encode())
    return ok and user is not None


def check_new_password(password):
    if not isinstance(password, str) or len(password) < 8:
        raise ApiError('Use a password with at least 8 characters.')
    if len(password.encode()) > 72:
        raise ApiError('Use a password of 72 characters or fewer.')
    return password


def make_token(user):
    return jwt.encode({
        'sub': str(user['_id']), 'v': user.get('token_version', 0),
        'iat': now(), 'exp': now() + timedelta(hours=settings.JWT_HOURS),
    }, settings.SECRET_KEY, algorithm='HS256')


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        header = request.headers.get('Authorization', '')
        try:
            claims = jwt.decode(header.removeprefix('Bearer '), settings.SECRET_KEY,
                                algorithms=['HS256'], options={'require': ['exp', 'sub']})
        except jwt.InvalidTokenError:
            raise ApiError('Your session has ended. Log in again.', 401)
        user = db.users.find_one({'_id': object_id(claims['sub'])})
        # Changing the password raises token_version, which ends every older session.
        if not user or user.get('token_version', 0) != claims.get('v'):
            raise ApiError('Your session has ended. Log in again.', 401)
        g.user, g.email = user, user['email']
        return f(*args, **kwargs)
    return wrapper


def one_at_a_time(f):
    """Runs money and numbering actions of one business one after another. Without this, two clicks at
    the same moment could both pass a check, such as "is this challan already billed?"."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        mine = {'_id': g.email, 'token': secrets.token_hex(8)}
        for _ in range(200):
            try:
                db.locks.insert_one({**mine, 'expires_at': now() + timedelta(seconds=30)})
                break
            except DuplicateKeyError:
                db.locks.delete_one({'_id': g.email, 'expires_at': {'$lt': now()}})  # left by a crash
                time.sleep(0.05)
        else:
            raise ApiError('Another change is still being saved. Try again in a moment.', 503)
        try:
            return f(*args, **kwargs)
        finally:
            db.locks.delete_one(mine)
    return wrapper


def limit(action, key, most, minutes=15):
    """Allow `most` attempts per window for each key."""
    slot = int(now().timestamp() // (minutes * 60))
    _id = hashlib.sha256(f'{action}|{key}|{slot}'.encode()).hexdigest()
    row = db.attempts.find_one_and_update(
        {'_id': _id},
        {'$inc': {'n': 1}, '$setOnInsert': {'expires_at': now() + timedelta(minutes=minutes)}},
        upsert=True, return_document=ReturnDocument.AFTER)
    if row['n'] > most:
        raise ApiError('Too many attempts. Wait 15 minutes and try again.', 429)
