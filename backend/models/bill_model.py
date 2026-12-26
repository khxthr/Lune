"""Documents (invoices, notes, quotations): cleaning, loading, balances and numbering."""
from bson import ObjectId
from pymongo import ReturnDocument

from config.db import db
from utils import gst
from utils.http import ApiError, choice, iso_date, number, object_id, text, today

# The first version of Lune printed this name on every invoice, so its bills keep it.
LEGACY_SELLER = 'Madras Heat Treaters'
LEGACY_UNITS = {'kg': 'KGS', 'grams': 'GMS', 'pcs': 'PCS', 'ltr': 'LTR', 'nos': 'NOS'}

BILLS = ('invoice', 'bill_of_supply')
OFFERS = ('quotation', 'proforma')
FIRST_DAY = '2017-07-01'  # GST began


def get_business(email):
    b = db.businesses.find_one({'user': email}) or {}
    b.pop('_id', None)
    b.pop('user', None)
    return {'registration': 'regular', 'turnover': 'upto5', **b}


# ---------- cleaning ----------

def clean_address(a):
    a = a if isinstance(a, dict) else {}
    return {
        'line': text(a.get('line'), 300), 'city': text(a.get('city'), 80),
        'stateCode': choice(a.get('stateCode'), gst.STATES, ''),
        'pincode': text(a.get('pincode'), 12), 'country': text(a.get('country'), 60) or 'India',
    }


def clean_party(p):
    p = p if isinstance(p, dict) else {}
    shipping = p.get('shipping')
    return {
        'name': text(p.get('name')), 'contact': text(p.get('contact')),
        'type': choice(p.get('type'), gst.CUSTOMER_TYPES, 'unregistered'),
        'gstin': text(p.get('gstin'), 15).upper().replace(' ', ''),
        'email': text(p.get('email')), 'phone': text(p.get('phone'), 30),
        'billing': clean_address(p.get('billing')),
        'shipping': clean_address(shipping) if isinstance(shipping, dict) and shipping.get('line') else None,
    }


def clean_line(l):
    l = l if isinstance(l, dict) else {}
    kind = choice(l.get('kind'), ('goods', 'service'), 'goods')
    taxability = choice(l.get('taxability'), gst.TAXABILITY, 'taxable')
    rate = number(l.get('gstRate'), minimum=0, maximum=100)
    if format(rate.normalize(), 'f') not in gst.RATES:
        raise ApiError(f'{rate}% is not a GST rate.')
    pct = choice(l.get('discountType'), ('pct', 'amt'), 'pct')
    return {
        'description': text(l.get('description'), 300), 'details': text(l.get('details'), 500),
        'kind': kind, 'hsn': text(l.get('hsn'), 8),
        'qty': float(number(l.get('qty'), places=3, minimum=0, maximum=10 ** 9)),
        'unit': choice(l.get('unit'), gst.UQC, 'NOS'),
        'rate': float(number(l.get('rate'), places=4, minimum=0, maximum=10 ** 10)),
        'discountType': pct,
        'discount': float(number(l.get('discount'), places=6 if pct == 'pct' else 2, minimum=0,
                                 maximum=100 if pct == 'pct' else 10 ** 12)),
        'taxability': taxability,
        'gstRate': float(rate) if taxability == 'taxable' else 0.0,
        'cessRate': float(number(l.get('cessRate'), places=2, minimum=0, maximum=300))
        if taxability == 'taxable' else 0.0,
        'challanId': text(l.get('challanId'), 24),
    }


def clean_doc(d):
    """Only known fields survive, so a request cannot set totals, status or owner."""
    lines = d.get('lines')
    lines = [clean_line(l) for l in lines] if isinstance(lines, list) else []
    if len(lines) > 200:
        raise ApiError('A document can have up to 200 items.')
    supply = choice(d.get('supplyType'), gst.SUPPLY_TYPES, 'domestic')
    off = choice(d.get('invoiceDiscountType'), ('pct', 'amt'), 'pct')
    source = d.get('source') if isinstance(d.get('source'), dict) else {}
    original = d.get('original') if isinstance(d.get('original'), dict) else {}
    kind = choice(d.get('docType'), gst.DOC_TYPES, 'invoice')
    if kind == gst.CHALLAN:  # its items are copied to an invoice one by one, so keep the prices plain
        d = {**d, 'taxInclusive': False, 'invoiceDiscount': 0, 'reverseCharge': False}
    doc_date = iso_date(d.get('docDate'), 'Document date') or today()
    if not FIRST_DAY <= doc_date <= f'{int(today()[:4]) + 1}{today()[4:8]}28':
        raise ApiError('Check the document date. It must be after GST began in July 2017 and within a year from now.')
    wanted = d.get('challans') if kind in BILLS and isinstance(d.get('challans'), list) else []
    return {
        'docType': kind,
        'challans': [{'id': text(c.get('id'), 24)} for c in wanted[:100] if isinstance(c, dict)],
        'challanReason': choice(d.get('challanReason'), gst.CHALLAN_REASONS, '') if kind == gst.CHALLAN else '',
        'docDate': doc_date, 'source': {'id': text(source.get('id'), 24)},
        'dueDate': iso_date(d.get('dueDate'), 'Due date'),
        'customerId': text(d.get('customerId'), 24), 'buyer': clean_party(d.get('buyer')),
        'supplyType': supply,
        'placeOfSupply': '96' if supply.startswith('export') else choice(d.get('placeOfSupply'), gst.STATES, ''),
        'reverseCharge': d.get('reverseCharge') is True, 'taxInclusive': d.get('taxInclusive') is True,
        'roundOff': d.get('roundOff') is not False, 'lines': lines,
        'invoiceDiscountType': off,
        'invoiceDiscount': float(number(d.get('invoiceDiscount'), places=2, minimum=0,
                                        maximum=100 if off == 'pct' else 10 ** 12)),
        'poNumber': text(d.get('poNumber'), 60), 'dcNo': text(d.get('dcNo'), 60),
        'paymentTerms': text(d.get('paymentTerms'), 100),
        'transporter': text(d.get('transporter'), 120), 'vehicleNo': text(d.get('vehicleNo'), 20).upper(),
        'ewayBillNo': text(d.get('ewayBillNo'), 20),
        'notes': text(d.get('notes'), 2000), 'terms': text(d.get('terms'), 3000),
        'original': {'id': text(original.get('id'), 24), 'number': text(original.get('number'), 30),
                     'date': iso_date(original.get('date'), 'Original invoice date')},
        'reason': choice(d.get('reason'), gst.NOTE_REASONS, ''),
    }


def apply_calculation(doc, seller):
    calc = gst.calculate(doc, seller)
    doc.update(lines=calc['lines'], totals=calc['totals'], taxTable=calc['taxTable'],
               interState=calc['interState'], ut=calc['ut'])
    return calc


# ---------- loading ----------

def _legacy(b):
    """Show a bill saved by the first version of Lune in today's shape. The stored bill is not changed."""
    def f(v):
        try:
            return round(float(v or 0), 2)
        except (TypeError, ValueError):
            return 0.0
    lines = []
    for i in b.get('items') or []:
        amount, c, s = f(i.get('amount')), f(i.get('cgst')), f(i.get('sgst'))
        lines.append({
            'description': str(i.get('product', '')), 'details': '', 'kind': 'goods', 'hsn': str(b.get('sacCode') or ''),
            'qty': f(i.get('qty')), 'unit': LEGACY_UNITS.get(i.get('unit'), 'OTH'), 'rate': f(i.get('price')),
            'discountType': 'pct', 'discount': 0, 'discountAmt': 0, 'taxability': 'taxable', 'gstRate': c + s, 'appliedGst': c + s,
            'appliedCess': 0, 'cessRate': 0, 'gross': amount, 'taxable': amount, 'cgst': f(amount * c / 100),
            'sgst': f(amount * s / 100), 'igst': 0, 'cess': 0, 'total': f(amount * (1 + (c + s) / 100)),
        })
    company, person = str(b.get('company') or ''), str(b.get('customer') or '')
    created = b.get('created_at')
    day = b.get('invoiceDate') or b.get('date') or (created.date().isoformat() if created else today())
    cgst, sgst, sub = f(b.get('cgst')), f(b.get('sgst')), f(b.get('subtotal'))
    buyer_gstin = str(b.get('customerGST') or '').upper()
    return {
        '_id': b['_id'], 'user': b.get('user'), 'legacy': True, 'docType': 'invoice',
        # Drafts in the first version were saved without an invoiceDate field.
        'status': b.get('status') or ('issued' if 'invoiceDate' in b else 'draft'),
        'number': str(b.get('invoiceNumber') or ''), 'docDate': str(day)[:10], 'dueDate': str(b.get('dueDate') or ''),
        'buyer': {'name': company or person, 'contact': person if company else '', 'gstin': buyer_gstin,
                  'type': 'registered' if buyer_gstin else 'unregistered', 'email': '', 'phone': '',
                  'billing': clean_address({}), 'shipping': None},
        'seller': {'legalName': LEGACY_SELLER, 'gstin': str(b.get('ourGST') or ''), 'registration': 'regular'},
        'supplyType': 'domestic', 'placeOfSupply': '', 'reverseCharge': False, 'taxInclusive': False,
        'roundOff': False, 'interState': False, 'ut': False, 'lines': lines,
        'totals': {'gross': sub, 'discount': 0, 'taxable': sub, 'cgst': cgst, 'sgst': sgst, 'igst': 0, 'cess': 0,
                   'tax': f(cgst + sgst), 'roundOff': 0, 'grand': f(b.get('grandTotal'))},
        'taxTable': [], 'poNumber': str(b.get('orderNo') or ''), 'dcNo': str(b.get('dcNo') or ''),
        'paymentTerms': str(b.get('paymentTerms') or ''), 'notes': '', 'terms': '', 'original': {}, 'reason': '',
        'payments': b.get('payments') or [], 'cancelReason': b.get('cancelReason', ''),
        'created_at': created, 'updated_at': b.get('updated_at'),
    }


def load(email, include=lambda b: True):
    """Every document of one business, newest first, with balances worked out."""
    docs = [b if b.get('docType') else _legacy(b) for b in db.bills.find({'user': email})]
    credits, invoiced = {}, {}
    for d in docs:
        if d['docType'] in BILLS and d['status'] == 'issued':
            for c in d.get('challans') or []:
                invoiced[c['id']] = {'id': str(d['_id']), 'number': d['number']}
            if (d.get('source') or {}).get('id'):
                invoiced.setdefault(d['source']['id'], {'id': str(d['_id']), 'number': d['number']})
    for d in docs:
        if d['docType'] == 'credit_note' and d['status'] == 'issued':
            key = (d.get('original') or {}).get('id')
            if key:
                credits[key] = credits.get(key, 0) + d['totals']['grand']
    day = today()
    for d in docs:
        paid = round(sum(p['amount'] for p in d.get('payments') or []), 2)
        credited = round(credits.get(str(d['_id']), 0), 2)
        due = 0
        if d['docType'] in gst.RECEIVABLE and d['status'] == 'issued':
            due = max(0, round(d['totals']['grand'] - paid - credited, 2))
        d.update(paid=paid, credited=credited, balance=due)
        if d['status'] != 'issued':
            d['state'] = d['status']
        elif d['docType'] == gst.CHALLAN:
            d['invoice'] = invoiced.get(str(d['_id']))
            d['state'] = 'invoiced' if d['invoice'] else 'to_invoice' \
                if gst.CHALLAN_REASONS.get(d.get('challanReason')) else 'issued'
        elif d['docType'] not in gst.RECEIVABLE:
            d['invoice'] = invoiced.get(str(d['_id'])) if d['docType'] in OFFERS else None
            d['state'] = 'invoiced' if d['invoice'] else 'issued'
        elif due <= 0:
            d['state'] = 'paid'
        elif d.get('dueDate') and d['dueDate'] < day:
            d['state'] = 'overdue'
        else:
            d['state'] = 'partial' if paid or credited else 'unpaid'
    docs = [d for d in docs if include(d)]
    docs.sort(key=lambda d: (d['docDate'], str(d['_id'])), reverse=True)
    return docs


def link_challans(email, doc):
    """Take each challan's number and date from the record, and drop any that is not this business's own."""
    ids = [ObjectId(c['id']) for c in doc.get('challans') or [] if ObjectId.is_valid(c['id'])]
    found = {str(c['_id']): c for c in db.bills.find(
        {'_id': {'$in': ids}, 'user': email, 'docType': gst.CHALLAN, 'number': {'$ne': ''}},
        {'number': 1, 'docDate': 1})} if ids else {}
    keep = list(dict.fromkeys(str(i) for i in ids if str(i) in found))
    doc['challans'] = [{'id': i, 'number': found[i]['number'], 'date': found[i]['docDate']} for i in keep]
    for line in doc['lines']:
        if line['challanId'] not in keep:
            line['challanId'] = ''


def link_source(email, doc):
    """The quotation an invoice was made from."""
    _id = doc['source']['id']
    found = db.bills.find_one({'_id': ObjectId(_id), 'user': email, 'docType': {'$in': OFFERS}}, {'number': 1}) \
        if doc['docType'] in BILLS and ObjectId.is_valid(_id) else None
    doc['source'] = {'id': _id, 'number': found['number']} if found else {}


def get(email, bill_id):
    _id = object_id(bill_id)
    found = load(email, lambda d: d['_id'] == _id)
    if not found:
        raise ApiError('This document does not exist.', 404)
    return found[0]


# ---------- numbering ----------

def series_prefix(seller, doc_type):
    return (seller.get('prefixes') or {}).get(doc_type) or gst.DOC_TYPES[doc_type]['prefix']


def next_number(email, seller, doc_type, day):
    """Consecutive within a financial year, at most 16 characters (rule 46(b))."""
    fy, prefix = gst.financial_year(day), series_prefix(seller, doc_type)
    row = db.counters.find_one_and_update(
        {'_id': f'{email}|{doc_type}|{fy}'}, {'$inc': {'n': 1}},
        upsert=True, return_document=ReturnDocument.AFTER)
    value = f"{prefix}/{fy}/{row['n']:04d}"
    if not gst.NUMBER_RE.fullmatch(value):
        raise ApiError(f'The number {value} is longer than 16 characters. Use a shorter prefix in Settings.')
    return value, f'{email}|{fy}|{value.upper()}'


def set_next(email, doc_type, fy, following):
    """Continue numbering from another system. Numbers can only move forward."""
    key = {'_id': f'{email}|{doc_type}|{fy}'}
    current = (db.counters.find_one(key) or {}).get('n', 0)
    if following == current + 1:
        return
    if following <= current:
        raise ApiError(f'The next invoice number must be {current + 1} or higher, because earlier numbers are used.')
    db.counters.update_one(key, {'$max': {'n': following - 1}}, upsert=True)


def peek_next(email, doc_type, fy):
    return (db.counters.find_one({'_id': f'{email}|{doc_type}|{fy}'}) or {}).get('n', 0) + 1
