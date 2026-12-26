import re
import secrets

from flask import Blueprint, Response, g, request

from config.db import db
from middleware.auth_middleware import limit, login_required, one_at_a_time
from models import bill_model as bills
from utils import gst, mailer
from utils.generate_invoice import build_pdf
from utils.http import ApiError, body, choice, iso_date, now, number, object_id, out, text, today

bp = Blueprint('bills', __name__, url_prefix='/api/bills')
MODES = ['UPI', 'Bank transfer', 'Cash', 'Cheque', 'Card', 'TDS deducted', 'Other']


def _key(doc):
    return {'_id': doc['_id'], 'user': g.email}


def _seller(doc):
    """Issued documents keep the business details they were issued with."""
    return doc.get('seller') or bills.get_business(g.email)


def _full(doc):
    seller = _seller(doc)
    result = out(doc)
    result.update(seller=seller, title=gst.title(doc, seller), declarations=gst.declarations(doc, seller),
                  words=gst.amount_in_words(doc['totals']['grand']))
    if not doc.get('legacy') and doc['status'] == 'issued':
        result['warnings'] = gst.check(doc, seller, {'totals': doc['totals'], 'lines': doc['lines'],
                                                     'interState': doc['interState']}, today())[1]
    return result


def _prepare(data):
    seller = bills.get_business(g.email)
    doc = bills.clean_doc(data)
    if seller['registration'] == 'composition' and doc['docType'] == 'invoice':
        doc['docType'] = 'bill_of_supply'
    bills.link_challans(g.email, doc)
    bills.link_source(g.email, doc)
    calc = bills.apply_calculation(doc, seller)
    return doc, seller, calc


@bp.post('/compute')
@login_required
def compute():
    """Live totals and checks while a document is being written. Saves nothing."""
    doc, seller, calc = _prepare(body())
    errors, warnings = gst.check(doc, seller, calc, today())
    fy = gst.financial_year(doc['docDate'])
    if db.bills.find_one({'user': g.email, 'docType': doc['docType'], 'fy': fy, 'docDate': {'$gt': doc['docDate']},
                          'status': {'$in': ['issued', 'cancelled']}}, {'_id': 1}):
        warnings.append('A document with a later date is already issued, so the numbers will not follow the dates.')
    return {'totals': doc['totals'], 'interState': doc['interState'], 'ut': doc['ut'], 'docType': doc['docType'],
            'lines': [{k: l[k] for k in ('taxable', 'total')} for l in doc['lines']],
            'title': gst.title(doc, seller), 'errors': errors, 'warnings': warnings}


@bp.get('')
@login_required
def index():
    a = request.args
    q, state, kind = text(a.get('q')).lower(), text(a.get('state')), text(a.get('type'))
    start, end = iso_date(a.get('from'), 'From'), iso_date(a.get('to'), 'To')
    customer = text(a.get('customer'))
    group = [k for k in text(a.get('group')).split(',') if k]

    def match(d):
        if kind and d['docType'] != kind or group and d['docType'] not in group:
            return False
        if state == 'open' and d['balance'] <= 0 or state not in ('', 'open') and d['state'] != state:
            return False
        if start and d['docDate'] < start or end and d['docDate'] > end:
            return False
        if customer and d.get('customerId') != customer:
            return False
        hay = ' '.join([d.get('number') or '', d['buyer']['name'], d['buyer']['contact'],
                        d['buyer']['gstin'], d.get('poNumber') or '']).lower()
        return q in hay

    found = bills.load(g.email, match)
    size = 25
    page = int(number(a.get('page'), default='1', minimum=1, maximum=10 ** 6))
    keep = ('docType', 'number', 'docDate', 'dueDate', 'state', 'status', 'balance', 'paid', 'legacy', 'invoice', 'challanReason')
    return {
        'count': len(found), 'page': page, 'pages': max(1, -(-len(found) // size)),
        'total': round(sum(d['totals']['grand'] for d in found if d['status'] == 'issued'), 2),
        'due': round(sum(d['balance'] for d in found), 2),
        'bills': [{'id': str(d['_id']), 'customer': d['buyer']['name'], 'grand': d['totals']['grand'],
                   **{k: d.get(k) for k in keep}} for d in found[(page - 1) * size:page * size]],
    }


@bp.get('/open-challans')
@login_required
def open_challans():
    """Challans of one customer that are not on an issued invoice yet."""
    customer = text(request.args.get('customer'), 24)
    found = bills.load(g.email, lambda d: d['docType'] == gst.CHALLAN and d['status'] == 'issued'
                       and not d['invoice'] and customer and d.get('customerId') == customer)
    return {'challans': [{'id': str(d['_id']), 'number': d['number'], 'date': d['docDate'], 'reason': d['challanReason'],
                          'grand': d['totals']['grand'], 'lines': d['lines']} for d in reversed(found)]}


@bp.post('')
@login_required
def create():
    doc, _, _ = _prepare(body())
    doc.update(user=g.email, status='draft', number='', payments=[], irn={}, created_at=now(), updated_at=now())
    _id = db.bills.insert_one(doc).inserted_id
    return _full(bills.get(g.email, _id)), 201


@bp.get('/<_id>')
@login_required
def show(_id):
    return _full(bills.get(g.email, _id))


@bp.put('/<_id>')
@login_required
def update(_id):
    doc, _, _ = _prepare(body())
    done = db.bills.update_one(
        {'_id': object_id(_id), 'user': g.email, 'status': 'draft', 'docType': {'$exists': True}},
        {'$set': {**doc, 'updated_at': now()}})
    if not done.matched_count:
        bills.get(g.email, _id)
        raise ApiError('An issued document cannot be edited. Use a credit or debit note, or cancel it.', 409)
    return _full(bills.get(g.email, _id))


@bp.delete('/<_id>')
@login_required
def remove(_id):
    doc = bills.get(g.email, _id)
    if doc['status'] != 'draft':
        raise ApiError('Only drafts can be deleted. Cancel this document so its number stays on record.', 409)
    # A legacy draft has no status field, so match either form.
    db.bills.delete_one({**_key(doc), 'status': {'$in': ['draft', None]}})
    return {'message': 'Draft deleted.'}


@bp.post('/<_id>/issue')
@login_required
@one_at_a_time
def issue(_id):
    doc = bills.get(g.email, _id)
    if doc.get('legacy'):
        raise ApiError('This draft is from the earlier version of Lune. Copy it to a new draft, then issue it.', 409)
    if doc['status'] != 'draft':
        raise ApiError('This document is already issued.', 409)
    seller = bills.get_business(g.email)
    calc = bills.apply_calculation(doc, seller)
    errors, _ = gst.check(doc, seller, calc, today())
    if doc['docType'] == 'credit_note' and (doc.get('original') or {}).get('id') and not errors:
        original = bills.get(g.email, doc['original']['id'])
        if original['status'] != 'issued':
            errors.append({'field': 'original', 'message': 'The original invoice is not an issued document.'})
        elif original['credited'] + doc['totals']['grand'] > original['totals']['grand'] + 0.005:
            left = original['totals']['grand'] - original['credited']
            errors.append({'field': 'lines', 'message': f'Credit notes cannot exceed the invoice. ₹{left:,.2f} is left to credit.'})
    for c in doc.get('challans') or []:
        challan = bills.get(g.email, c['id'])
        if challan['status'] != 'issued':
            errors.append({'field': 'challans', 'message': f"Challan {c['number']} is cancelled. Remove it from this invoice."})
        elif challan['invoice']:
            errors.append({'field': 'challans', 'message': f"Challan {c['number']} is already on invoice {challan['invoice']['number']}."})
        elif challan.get('customerId') != doc.get('customerId'):
            errors.append({'field': 'challans', 'message': f"Challan {c['number']} belongs to another customer."})
    if errors:
        raise ApiError('Fix these before issuing.', 422, errors)
    # Claim the draft first, so two clicks can never use two numbers.
    if not db.bills.update_one({**_key(doc), 'status': 'draft'}, {'$set': {'status': 'issuing'}}).matched_count:
        raise ApiError('This document is already being issued.', 409)
    try:
        value, series = bills.next_number(g.email, seller, doc['docType'], doc['docDate'])
        snapshot = {k: v for k, v in seller.items() if k not in ('prefixes', 'updated_at', 'terms', 'notes')}
        db.bills.update_one(_key(doc), {'$set': {
            'status': 'issued', 'number': value, 'seriesKey': series, 'fy': gst.financial_year(doc['docDate']),
            'seller': snapshot, 'issued_at': now(), 'updated_at': now(),
            **{k: doc[k] for k in ('lines', 'totals', 'taxTable', 'interState', 'ut')}}})
    except Exception:
        db.bills.update_one({**_key(doc), 'status': 'issuing'}, {'$set': {'status': 'draft'}})
        raise
    return _full(bills.get(g.email, _id))


@bp.post('/<_id>/cancel')
@login_required
@one_at_a_time
def cancel(_id):
    doc, reason = bills.get(g.email, _id), text(body().get('reason'), 300)
    if doc['status'] != 'issued':
        raise ApiError('Only issued documents can be cancelled.', 409)
    if not reason:
        raise ApiError('Give a reason for the cancellation.')
    if doc.get('invoice') and doc['docType'] == gst.CHALLAN:
        raise ApiError(f"This challan is on invoice {doc['invoice']['number']}. Cancel that invoice first.", 409)
    if doc['paid']:
        raise ApiError('Remove the recorded payments first, or issue a credit note.', 409)
    if doc['credited']:
        raise ApiError('This invoice has credit notes. Cancel those first.', 409)
    db.bills.update_one(_key(doc), {'$set': {'status': 'cancelled', 'cancelReason': reason,
                                             'cancelled_at': now(), 'updated_at': now()}})
    return _full(bills.get(g.email, _id))


@bp.post('/<_id>/payments')
@login_required
@one_at_a_time
def add_payment(_id):
    doc, d = bills.get(g.email, _id), body()
    amount = float(number(d.get('amount'), places=2, minimum=0))
    if doc['docType'] not in gst.RECEIVABLE or doc['status'] != 'issued':
        raise ApiError('Payments can be recorded only on issued invoices.', 409)
    if amount <= 0:
        raise ApiError('Enter an amount above zero.')
    if iso_date(d.get('date'), 'Payment date') > today():
        raise ApiError('The payment date is in the future.')
    if amount > doc['balance'] + 0.005:
        raise ApiError(f"Only ₹{doc['balance']:,.2f} is due on this invoice.")
    payment = {'id': secrets.token_hex(6), 'amount': amount, 'date': iso_date(d.get('date'), 'Payment date') or today(),
               'mode': choice(d.get('mode'), MODES, 'Other'), 'reference': text(d.get('reference'), 80)}
    # Fails if another payment was saved since the balance was read.
    count = len(doc.get('payments') or [])
    guard = {f'payments.{count}': {'$exists': False}}
    if count:
        guard['payments.' + str(count - 1) + '.id'] = doc['payments'][-1]['id']
    done = db.bills.update_one({**_key(doc), **guard}, {'$push': {'payments': payment}, '$set': {'updated_at': now()}})
    if not done.matched_count:
        raise ApiError('This invoice was just updated. Check the balance and try again.', 409)
    return _full(bills.get(g.email, _id)), 201


@bp.delete('/<_id>/payments/<pid>')
@login_required
@one_at_a_time
def remove_payment(_id, pid):
    doc = bills.get(g.email, _id)
    db.bills.update_one(_key(doc), {'$pull': {'payments': {'id': pid}}, '$set': {'updated_at': now()}})
    return _full(bills.get(g.email, _id))


@bp.put('/<_id>/compliance')
@login_required
def compliance(_id):
    """E-invoice and e-way bill references arrive after issue, so they can be added later."""
    doc, d = bills.get(g.email, _id), body()
    if doc.get('legacy') or doc['status'] != 'issued':
        raise ApiError('Add these details after issuing the document.', 409)
    irn = text(d.get('irn'), 64).lower()
    if irn and not re.fullmatch(r'[0-9a-f]{64}', irn):
        raise ApiError('An IRN has 64 characters (0-9 and a-f).')
    eway = re.sub(r'\s', '', text(d.get('ewayBillNo'), 20))
    if eway and not re.fullmatch(r'\d{12}', eway):
        raise ApiError('An e-way bill number has 12 digits.')
    db.bills.update_one(_key(doc), {'$set': {
        'irn': {'irn': irn, 'ackNo': text(d.get('ackNo'), 30), 'ackDate': iso_date(d.get('ackDate'), 'Acknowledgement date'),
                'qr': text(d.get('qr'), 2500)},
        'ewayBillNo': eway, 'vehicleNo': text(d.get('vehicleNo'), 20).upper(),
        'transporter': text(d.get('transporter'), 120), 'updated_at': now()}})
    return _full(bills.get(g.email, _id))


@bp.post('/<_id>/copy')
@login_required
def copy(_id):
    """New draft from an existing document: a duplicate, an invoice from a quotation, or a note on an invoice."""
    src, business = bills.get(g.email, _id), bills.get_business(g.email)
    kind = choice(body().get('to'), gst.DOC_TYPES, src['docType'])
    if kind in gst.NOTES and (src['docType'] not in gst.RECEIVABLE or src['status'] != 'issued'):
        raise ApiError('Credit and debit notes are made from issued invoices.', 409)
    data = {k: src.get(k) for k in ('dueDate', 'customerId', 'buyer', 'supplyType', 'placeOfSupply', 'reverseCharge',
                                    'taxInclusive', 'roundOff', 'lines', 'invoiceDiscount', 'invoiceDiscountType', 'poNumber', 'dcNo', 'paymentTerms', 'notes', 'terms')}
    data.update(docType=kind, docDate=today(), dueDate='')
    if src.get('legacy'):
        data['placeOfSupply'] = src['buyer']['gstin'][:2] or business.get('stateCode', '')
    if src['docType'] == gst.CHALLAN and kind in bills.BILLS:
        if src['status'] != 'issued':
            raise ApiError('Issue the challan before making its invoice.', 409)
        if src['invoice']:
            raise ApiError(f"This challan is already on invoice {src['invoice']['number']}.", 409)
        data['challans'] = [{'id': str(src['_id'])}]
        data['lines'] = [{**l, 'challanId': str(src['_id'])} for l in src['lines']]
    elif kind == gst.CHALLAN:
        data['challanReason'] = src.get('challanReason')
    if src['docType'] in bills.OFFERS and kind in bills.BILLS:
        data['source'] = {'id': str(src['_id'])}
    if kind in gst.NOTES:
        # Keep the discount as a percentage of each item, so it stays right when only part is returned.
        if src.get('invoiceDiscount') or any(l.get('discountType') == 'amt' for l in src['lines']):
            data['invoiceDiscount'] = 0
            data['lines'] = [{**l, 'discountType': 'pct',
                              'discount': round(l['discountAmt'] / l['gross'] * 100, 6) if l['gross'] else 0}
                             for l in src['lines']]
        data['original'] = {'id': str(src['_id']), 'number': src['number'], 'date': src['docDate']}
    doc, _, _ = _prepare(data)
    doc.update(user=g.email, status='draft', number='', payments=[], irn={}, created_at=now(), updated_at=now())
    return {'id': str(db.bills.insert_one(doc).inserted_id)}, 201


def _pdf(doc, copies=1):
    full = _full(doc)
    full['ut'] = doc.get('ut')
    return build_pdf(full, copies)


def _filename(doc):
    return re.sub(r'[^A-Za-z0-9-]+', '-', doc.get('number') or 'draft').strip('-') + '.pdf'


@bp.get('/<_id>/pdf')
@login_required
def pdf(_id):
    doc = bills.get(g.email, _id)
    data = _pdf(doc, 3 if request.args.get('copies') == 'all' else 1)
    return Response(data, mimetype='application/pdf',
                    headers={'Content-Disposition': f'attachment; filename="{_filename(doc)}"'})


@bp.post('/<_id>/email')
@login_required
def email(_id):
    doc, d = bills.get(g.email, _id), body()
    to = text(d.get('to'), 254)
    if doc['status'] != 'issued':
        raise ApiError('Issue the document before emailing it.', 409)
    if not re.fullmatch(r'[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+', to):
        raise ApiError('Enter one valid email address.')
    limit('email', g.email, 30)
    seller = _seller(doc)
    name = seller.get('tradeName') or seller['legalName']
    try:
        mailer.send(to, text(d.get('subject')) or f"{gst.title(doc, seller)} {doc['number']} from {name}",
                    text(d.get('message'), 3000), (_filename(doc), _pdf(doc)), seller.get('email') or None)
    except (OSError, ValueError):
        raise ApiError('The email could not be sent. Check the email settings on the server.', 502)
    return {'message': f'Sent to {to}.'}
