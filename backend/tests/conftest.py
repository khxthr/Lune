"""Tests run against a real MongoDB, in a throwaway database."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.update(MONGO_DB='lune_test', SECRET_KEY='t' * 40, SMTP_HOST='', TRUSTED_PROXIES='0')

import pytest

from app import create_app
from config.db import client, db
from utils.gst import gstin_check_digit


def gstin(state, pan='ABCDE1234F'):
    body = f'{state}{pan}1Z'
    return body + gstin_check_digit(body)


@pytest.fixture
def app():
    client.drop_database('lune_test')
    yield create_app()
    client.drop_database('lune_test')


class Api:
    def __init__(self, app, email):
        self.http = app.test_client()
        r = self.http.post('/api/signup', json={'email': email, 'password': 'correct horse'})
        assert r.status_code == 201, r.json
        self.head = {'Authorization': 'Bearer ' + r.json['token']}

    def __call__(self, method, path, json=None):
        return self.http.open('/api' + path, method=method, json=json, headers=self.head)


BUSINESS = {'legalName': 'Madras Heat Treaters', 'registration': 'regular', 'gstin': gstin('33'), 'address': '12 Mount Road',
            'city': 'Chennai', 'pincode': '600002', 'turnover': 'upto5', 'upi': 'mht@okbank'}


@pytest.fixture
def api(app):
    a = Api(app, 'one@example.com')
    assert a('PUT', '/business', BUSINESS).status_code == 200
    return a


@pytest.fixture
def other(app):
    return Api(app, 'two@example.com')


def doc(**over):
    return {'docType': 'invoice', 'docDate': '2026-12-10', 'supplyType': 'domestic', 'placeOfSupply': '33',
            'buyer': {'name': 'Kaveri Tools', 'type': 'registered', 'gstin': gstin('33', 'KAVER1234T'),
                      'billing': {'line': '4 Anna Salai', 'city': 'Chennai', 'stateCode': '33', 'pincode': '600002'}},
            'lines': [{'description': 'Gear hardening', 'kind': 'service', 'hsn': '9988', 'qty': 10, 'rate': 100, 'gstRate': 18}], **over}
