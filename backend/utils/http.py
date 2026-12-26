"""Input cleaning shared by the routes. Everything stored passes through here,
so a request can never put an object where text is expected."""
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from bson import ObjectId
from flask import request

IST = timezone(timedelta(hours=5, minutes=30))


class ApiError(Exception):
    def __init__(self, message, status=400, errors=None):
        super().__init__(message)
        self.message, self.status, self.errors = message, status, errors


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError('Send the details as JSON.')
    return data


def text(value, limit=200):
    if value is None or isinstance(value, (dict, list, bool)):
        return ''
    return str(value).replace('\x00', '').strip()[:limit]


def number(value, default='0', places=None, minimum=None, maximum=None):
    if isinstance(value, bool) or isinstance(value, (dict, list)):
        value = default
    try:
        d = Decimal(str(value if value not in (None, '') else default))
    except InvalidOperation:
        raise ApiError(f'"{text(value, 30)}" is not a number.')
    if not d.is_finite():
        raise ApiError('Numbers must be finite.')
    if minimum is not None and d < Decimal(str(minimum)):
        raise ApiError(f'{d} is below the minimum of {minimum}.')
    if maximum is not None and d > Decimal(str(maximum)):
        raise ApiError(f'{d} is above the maximum of {maximum}.')
    return round(d, places) if places is not None else d


def iso_date(value, field='Date', required=False):
    value = text(value, 10)
    if not value:
        if required:
            raise ApiError(f'{field} is required.')
        return ''
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ApiError(f'{field} is not a valid date.')
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ApiError(f'{field} is not a valid date.')
    return value


def choice(value, allowed, default):
    value = text(value, 40)
    return value if value in allowed else default


def object_id(value):
    if not ObjectId.is_valid(str(value)):
        raise ApiError('Not found.', 404)
    return ObjectId(str(value))


def now():
    return datetime.now(timezone.utc)


def today():
    return datetime.now(IST).date().isoformat()


def out(doc):
    """MongoDB document to JSON."""
    doc = dict(doc)
    if '_id' in doc:
        doc['id'] = str(doc.pop('_id'))
    doc.pop('user', None)
    doc.pop('seriesKey', None)
    for k, v in doc.items():
        if isinstance(v, datetime):
            doc[k] = v.isoformat()
        elif isinstance(v, ObjectId):
            doc[k] = str(v)
    return doc
