"""Business profile, customers and items."""
import base64
import binascii
import io
import json
import re

from flask import Blueprint, Response, g
from PIL import Image

from config import settings
from config.db import db
from middleware.auth_middleware import login_required
from models import bill_model as bills
from utils import gst
from utils.http import ApiError, body, choice, now, number, object_id, out, text, today

bp = Blueprint('masters', __name__, url_prefix='/api')


@bp.get('/config')
def config():
    return {
        'emailEnabled': settings.EMAIL_ENABLED, 'today': today(), 'states': gst.STATES,
        'rates': gst.RATES, 'mainRates': gst.MAIN_RATES, 'units': gst.UQC,
        'docTypes': {k: v['label'] for k, v in gst.DOC_TYPES.items()},
        'supplyTypes': gst.SUPPLY_TYPES, 'registrations': gst.REGISTRATIONS,
        'customerTypes': gst.CUSTOMER_TYPES, 'taxability': gst.TAXABILITY,
        'turnover': gst.TURNOVER, 'reasons': gst.NOTE_REASONS, 'challanReasons': list(gst.CHALLAN_REASONS),
    }


# ---------- business ----------

def _logo(value):
    value = value if isinstance(value, str) else ''
    if not value:
        return ''
    match = re.fullmatch(r'data:image/(?:png|jpeg);base64,([A-Za-z0-9+/=]+)', value)
    if not match or len(value) > 400_000:
        raise ApiError('Use a PNG or JPG logo under 300 KB.')
    try:
        img = Image.open(io.BytesIO(base64.b64decode(match[1], validate=True)))
        if img.format not in ('PNG', 'JPEG') or max(img.size) > 3000:
            raise ValueError
        img.verify()
    except (ValueError, OSError, SyntaxError, binascii.Error, Image.DecompressionBombError):
        raise ApiError('This logo could not be read. Use a PNG or JPG up to 3000 pixels wide.')
    return value


def _business(email):
    b = bills.get_business(email)
    fy = gst.financial_year(today())
    b.update(fy=fy, nextInvoice=bills.peek_next(email, 'invoice', fy),
             prefixes={k: bills.series_prefix(b, k) for k in gst.DOC_TYPES},
             complete=bool(b.get('legalName') and b.get('address') and b.get('stateCode')))
    return b


@bp.get('/business')
@login_required
def get_business():
    return _business(g.email)


@bp.put('/business')
@login_required
def save_business():
    d = body()
    registration = choice(d.get('registration'), gst.REGISTRATIONS, 'regular')
    gstin = text(d.get('gstin'), 15).upper().replace(' ', '')
    state = choice(d.get('stateCode'), gst.STATES, '')
    name = text(d.get('legalName'))
    if not name:
        raise ApiError('Enter your business name.')
    if registration == 'unregistered':
        gstin = ''
    else:
        problem = gst.gstin_error(gstin, supplier=True)
        if problem:
            raise ApiError(problem)
        if state and state != gstin[:2]:
            raise ApiError(f'Your GSTIN starts with {gstin[:2]}, which is {gst.STATES[gstin[:2]]}, but the state is '
                           f'{gst.STATES[state]}. Correct the GSTIN or the state.')
        state = gstin[:2]
    if not state:
        raise ApiError('Choose your state.')
    prefixes = {}
    given = d.get('prefixes') if isinstance(d.get('prefixes'), dict) else {}
    for kind, info in gst.DOC_TYPES.items():
        p = text(given.get(kind), 10).upper() or info['prefix']
        if not re.fullmatch(r'[A-Z0-9-]{1,4}', p):
            raise ApiError(f"{info['label']} prefix: use 1 to 4 letters, digits or hyphens.")
        prefixes[kind] = p
    if len(set(prefixes.values())) != len(prefixes):
        raise ApiError('Each document type needs its own prefix.')
    ifsc = text(d.get('ifsc'), 11).upper()
    if ifsc and not re.fullmatch(r'[A-Z]{4}0[A-Z0-9]{6}', ifsc):
        raise ApiError('The IFSC should look like ABCD0123456.')
    upi = text(d.get('upi'), 80)
    if upi and not re.fullmatch(r'[A-Za-z0-9._-]+@[A-Za-z0-9.-]+', upi):
        raise ApiError('The UPI ID should look like name@bank.')
    doc = {
        'registration': registration, 'legalName': name, 'tradeName': text(d.get('tradeName')),
        'tagline': text(d.get('tagline')), 'gstin': gstin,
        'pan': gstin[2:12] if gstin else text(d.get('pan'), 10).upper(), 'stateCode': state,
        'address': text(d.get('address'), 300), 'city': text(d.get('city'), 80), 'pincode': text(d.get('pincode'), 6),
        'phone': text(d.get('phone'), 30), 'email': text(d.get('email')), 'website': text(d.get('website')),
        'turnover': choice(d.get('turnover'), gst.TURNOVER, 'upto5'), 'lut': text(d.get('lut'), 40).upper(),
        'bankName': text(d.get('bankName')), 'accountName': text(d.get('accountName')),
        'accountNumber': text(d.get('accountNumber'), 30), 'ifsc': ifsc, 'upi': upi,
        'signatory': text(d.get('signatory'), 100), 'terms': text(d.get('terms'), 3000), 'notes': text(d.get('notes'), 2000),
        'dueDays': int(number(d.get('dueDays'), default='30', minimum=0, maximum=365)),
        'prefixes': prefixes, 'logo': _logo(d.get('logo')), 'updated_at': now(),
    }
    if d.get('nextInvoice') not in (None, ''):
        bills.set_next(g.email, 'invoice', gst.financial_year(today()),
                       int(number(d['nextInvoice'], minimum=1, maximum=99999)))
    db.businesses.update_one({'user': g.email}, {'$set': doc}, upsert=True)
    return _business(g.email)


@bp.get('/export')
@login_required
def export():
    """Everything this account has stored, as one file to keep as a backup."""
    mine = {'user': g.email}
    data = {'exported_at': now().isoformat(), 'account': g.email, 'business': bills.get_business(g.email),
            **{name: [out(x) for x in db[name].find(mine)] for name in ('customers', 'items', 'bills')}}
    return Response(json.dumps(data, default=str, ensure_ascii=False, indent=1), mimetype='application/json',
                    headers={'Content-Disposition': f'attachment; filename="lune-backup-{today()}.json"'})


# ---------- customers ----------

def _customer(d):
    c = bills.clean_party(d)
    if not c['name']:
        raise ApiError('Enter the customer’s name.')
    if c['type'] in ('registered', 'sez'):
        problem = gst.gstin_error(c['gstin'])
        if problem:
            raise ApiError(problem)
        c['billing']['stateCode'] = c['billing']['stateCode'] or c['gstin'][:2]
    else:
        c['gstin'] = ''
    if c['type'] == 'overseas':
        c['billing']['stateCode'] = ''
        if c['billing']['country'].lower() == 'india':
            raise ApiError('Enter the overseas customer’s country.')
    c['notes'] = text(d.get('notes'), 1000)
    return c


def _item(d):
    line = bills.clean_line(d)
    if not line['description']:
        raise ApiError('Enter the item’s name.')
    hsn = line['hsn']
    if hsn and not re.fullmatch(r'\d{4}|\d{6}|\d{8}', hsn):
        raise ApiError('HSN and SAC codes have 4, 6 or 8 digits.')
    if hsn and line['kind'] == 'service' and not hsn.startswith('99'):
        raise ApiError('SAC codes for services start with 99.')
    keep = {k: line[k] for k in ('description', 'details', 'kind', 'hsn', 'unit', 'rate',
                                 'taxability', 'gstRate', 'cessRate')}
    return {'name': line['description'], **keep}


def _with_outstanding(rows):
    """What each customer still owes, from the same balances the invoices show."""
    due = {}
    for d in bills.load(g.email, lambda d: d['balance'] > 0):
        due[d.get('customerId')] = due.get(d.get('customerId'), 0) + d['balance']
    return [{**r, 'outstanding': round(due.get(r['id'], 0), 2)} for r in rows]


def _crud(name, clean, extend=lambda rows: rows):
    coll = db[name]

    @login_required
    def index():
        return {name: extend([out(x) for x in coll.find({'user': g.email}).sort('name', 1)])}

    @login_required
    def create():
        cleaned = clean(body())
        if name == 'customers' and cleaned['gstin']:
            same = coll.find_one({'user': g.email, 'gstin': cleaned['gstin'], 'name': cleaned['name']})
            if same:
                raise ApiError(f"{cleaned['name']} is already in your customers with this GSTIN.", 409)
        doc = {**cleaned, 'user': g.email, 'created_at': now()}
        doc['_id'] = coll.insert_one(doc).inserted_id
        return out(doc), 201

    @login_required
    def update(_id):
        doc = clean(body())
        key = {'_id': object_id(_id), 'user': g.email}
        if not coll.update_one(key, {'$set': doc}).matched_count:
            raise ApiError('Not found.', 404)
        return out(coll.find_one(key))

    @login_required
    def remove(_id):
        if name == 'customers' and bills.load(g.email, lambda d: d['balance'] > 0 and d.get('customerId') == _id):
            raise ApiError('This customer still owes you money. Settle or cancel their invoices first.', 409)
        if not coll.delete_one({'_id': object_id(_id), 'user': g.email}).deleted_count:
            raise ApiError('Not found.', 404)
        return {'message': 'Deleted.'}

    bp.add_url_rule(f'/{name}', f'{name}_index', index, methods=['GET'])
    bp.add_url_rule(f'/{name}', f'{name}_create', create, methods=['POST'])
    bp.add_url_rule(f'/{name}/<_id>', f'{name}_update', update, methods=['PUT'])
    bp.add_url_rule(f'/{name}/<_id>', f'{name}_remove', remove, methods=['DELETE'])


_crud('customers', _customer, _with_outstanding)
_crud('items', _item)
