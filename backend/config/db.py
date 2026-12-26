"""MongoDB connection and indexes."""
from pymongo import ASCENDING, DESCENDING, MongoClient

from config import settings

client = MongoClient(settings.MONGO_URI, serverSelectionTimeoutMS=5000)
db = client[settings.MONGO_DB]


def ensure_indexes():
    db.users.create_index('email', unique=True)
    db.bills.create_index('user')
    db.bills.create_index([('user', ASCENDING), ('docDate', DESCENDING)])
    # One number per business, financial year and document. Bills saved by the first
    # version of Lune have no "seriesKey", so they are left as they are.
    db.bills.create_index('seriesKey', unique=True,
                          partialFilterExpression={'seriesKey': {'$type': 'string'}})
    db.businesses.create_index('user', unique=True)
    db.customers.create_index([('user', ASCENDING), ('name', ASCENDING)])
    db.items.create_index([('user', ASCENDING), ('name', ASCENDING)])
    db.resets.create_index('expires_at', expireAfterSeconds=0)
    db.attempts.create_index('expires_at', expireAfterSeconds=0)
    db.locks.create_index('expires_at', expireAfterSeconds=0)
    # A crash in the middle of issuing leaves a draft half-claimed. Release it.
    db.bills.update_many({'status': 'issuing', 'seriesKey': {'$exists': False}}, {'$set': {'status': 'draft'}})
