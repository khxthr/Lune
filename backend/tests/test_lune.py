import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from bson import ObjectId

from config.db import db
from tests.conftest import BUSINESS, Api, doc, gstin
from utils import gst
from utils.http import now


def issue(api, **over):
    r = api('POST', '/bills', doc(**over))
    assert r.status_code == 201, r.json
    return api('POST', f"/bills/{r.json['id']}/issue")


# ---------- GST rules ----------

def test_gstin():
    # Published sample GSTIN with a known check digit.
    assert gst.gstin_error('27AAPFU0939F1ZV', supplier=True) is None
    assert 'typing mistake' in gst.gstin_error('27AAPFU0939F1ZX')
    assert gst.gstin_error('99AAPFU0939F1ZV')
    assert gst.gstin_error('27AAPFU')


@pytest.mark.parametrize('day,fy', [('2026-03-31', '25-26'), ('2026-04-01', '26-27'), ('2099-12-01', '99-00')])
def test_financial_year(day, fy):
    assert gst.financial_year(day) == fy


@pytest.mark.parametrize('n,words', [
    (0, 'Rupees Zero Only'), (1180, 'Rupees One Thousand One Hundred Eighty Only'),
    (12345678.5, 'Rupees One Crore Twenty Three Lakh Forty Five Thousand Six Hundred Seventy Eight and Fifty Paise Only'),
    (1000000000, 'Rupees One Hundred Crore Only')])
def test_words(n, words):
    assert gst.amount_in_words(n) == words


def calc(state='33', pos='33', **over):
    line = {'description': 'x', 'qty': 1, 'rate': 1000, 'gstRate': 18, 'taxability': 'taxable', 'kind': 'goods', 'hsn': '7318'}
    line.update(over.pop('line', {}))
    return gst.calculate({'docType': 'invoice', 'supplyType': 'domestic', 'placeOfSupply': pos, 'lines': [line], **over},
                         {'stateCode': state, 'registration': over.pop('registration', 'regular')})


def test_tax_split():
    t = calc()['totals']
    assert (t['cgst'], t['sgst'], t['igst'], t['grand']) == (90, 90, 0, 1180)
    t = calc(pos='29')['totals']
    assert (t['cgst'], t['sgst'], t['igst'], t['grand']) == (0, 0, 180, 1180)
    assert calc('04', '04')['ut'] and not calc()['ut']
    assert calc('07', '07')['ut'] is False  # Delhi has a legislature


def test_inclusive_discount_rounding_cess():
    t = calc(taxInclusive=True, line={'rate': 1180})['totals']
    assert (t['taxable'], t['grand']) == (1000, 1180)
    t = calc(line={'discount': 10})['totals']
    assert (t['discount'], t['taxable'], t['grand']) == (100, 900, 1062)
    t = calc(line={'rate': 99.99})['totals']
    assert (t['cgst'], t['roundOff'], t['grand']) == (9.0, 0.01, 118)
    t = calc(line={'gstRate': 28, 'cessRate': 12})['totals']
    assert (t['cess'], t['grand']) == (120, 1400)


def test_reverse_charge_and_zero_rated():
    t = calc(reverseCharge=True)['totals']
    assert (t['tax'], t['grand']) == (180, 1000)
    assert calc(supplyType='export_lut', pos='96')['totals']['tax'] == 0
    assert calc(supplyType='sez_pay')['totals']['igst'] == 180  # SEZ is inter-state even in the same state


# ---------- accounts ----------

def test_password_reset_needs_the_emailed_token(app):
    api = Api(app, 'a@example.com')
    c = app.test_client()
    # The old hole: email plus new password was enough.
    r = c.post('/api/reset-password', json={'email': 'a@example.com', 'password': 'hacked-password'})
    assert r.status_code == 400
    assert c.post('/api/login', json={'email': 'a@example.com', 'password': 'hacked-password'}).status_code == 401
    assert c.post('/api/forgot-password', json={'email': 'a@example.com'}).status_code == 503

    db.resets.insert_one({'_id': hashlib.sha256(b'tok').hexdigest(), 'email': 'a@example.com', 'expires_at': now() + timedelta(minutes=5)})
    ok = {'token': 'tok', 'password': 'brand new pass'}
    assert c.post('/api/reset-password', json=ok).status_code == 200
    assert c.post('/api/reset-password', json=ok).status_code == 400  # works once
    assert api('GET', '/me').status_code == 401  # older sessions end
    assert c.post('/api/login', json={'email': 'a@example.com', 'password': 'brand new pass'}).status_code == 200

    db.resets.insert_one({'_id': hashlib.sha256(b'old').hexdigest(), 'email': 'a@example.com', 'expires_at': now() - timedelta(seconds=5)})
    assert c.post('/api/reset-password', json={'token': 'old', 'password': 'whatever123'}).status_code == 400


def test_token_signed_with_the_old_public_key_is_refused(app):
    import jwt
    api = Api(app, 'a@example.com')
    user = db.users.find_one()
    forged = jwt.encode({'sub': str(user['_id']), 'v': 0, 'exp': now() + timedelta(hours=1)},
                        'your-secret-key-change-in-production', algorithm='HS256')
    assert app.test_client().get('/api/me', headers={'Authorization': f'Bearer {forged}'}).status_code == 401
    assert api('GET', '/me').status_code == 200


def test_login_limit_and_bad_input(app):
    Api(app, 'a@example.com')
    c = app.test_client()
    codes = [c.post('/api/login', json={'email': 'a@example.com', 'password': 'x'}).status_code for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    assert c.post('/api/login', json={'email': {'$ne': ''}, 'password': {'$ne': ''}}).status_code == 400
    assert c.get('/api/bills').status_code == 401
    assert c.get('/.env').status_code == 404 and c.get('/../backend/app.py').status_code == 404


# ---------- documents ----------

def test_issue_numbers_and_locks(api):
    a, b = issue(api).json, issue(api).json
    assert (a['number'], b['number']) == ('INV/26-27/0001', 'INV/26-27/0002')
    assert a['totals']['grand'] == 1180 and a['title'] == 'Tax invoice' and a['state'] == 'unpaid'
    assert issue(api, docDate='2026-03-30').json['number'] == 'INV/25-26/0001'
    assert api('PUT', f"/bills/{a['id']}", doc()).status_code == 409
    assert api('DELETE', f"/bills/{a['id']}").status_code == 409
    assert api('POST', f"/bills/{a['id']}/issue").status_code == 409
    assert api('POST', f"/bills/{a['id']}/cancel", {'reason': 'Wrong customer'}).json['state'] == 'cancelled'
    assert issue(api).json['number'] == 'INV/26-27/0003'  # a cancelled number is not reused


def test_parallel_issue_gives_unique_consecutive_numbers(app, api):
    ids = [api('POST', '/bills', doc()).json['id'] for _ in range(12)]
    with ThreadPoolExecutor(8) as pool:
        # Every draft is submitted twice, as a double click would.
        res = list(pool.map(lambda i: api('POST', f'/bills/{i}/issue').status_code, ids * 2))
    assert sorted(res) == [200] * 12 + [409] * 12
    numbers = sorted(d['number'] for d in db.bills.find())
    assert numbers == [f'INV/26-27/{n:04d}' for n in range(1, 13)]


def test_browser_cannot_set_totals_status_or_owner(api):
    r = api('POST', '/bills', doc(totals={'grand': 1}, status='issued', user='two@example.com', number='X1', payments=[{'amount': 5}]))
    assert r.json['totals']['grand'] == 1180 and r.json['status'] == 'draft' and r.json['number'] == ''
    assert db.bills.find_one()['user'] == 'one@example.com'


def errors(r):
    assert r.status_code == 422, r.json
    return ' '.join(e['message'] for e in r.json['errors'])


def test_required_details(api):
    line = doc()['lines'][0]
    assert 'SAC code' in errors(issue(api, lines=[{**line, 'hsn': ''}]))
    bad = doc()['buyer'] | {'gstin': '33ABCDE1234F1Z0'}
    assert 'GSTIN' in errors(issue(api, buyer=bad))
    consumer = {'name': 'Asha', 'type': 'unregistered'}
    assert issue(api, buyer=consumer, lines=[{**line, 'hsn': '', 'rate': 4999.9}]).status_code == 200
    assert '50,000' in errors(issue(api, buyer=consumer, lines=[{**line, 'rate': 5000}]))
    assert 'bill of supply' in errors(issue(api, lines=[{**line, 'taxability': 'exempt'}]))
    assert 'Use a tax invoice' in errors(issue(api, docType='bill_of_supply'))
    assert 'LUT' in errors(issue(api, supplyType='export_lut', buyer={'name': 'Acme', 'type': 'overseas', 'billing': {'line': '1 Main St', 'country': 'USA'}}))
    api('PUT', '/business', {**BUSINESS, 'turnover': 'above10'})
    assert '6 digits' in errors(issue(api))
    r = issue(api, lines=[{**line, 'hsn': '998873'}])
    assert '30 days' in ' '.join(r.json['warnings'])


def test_discount_survives_saving_and_issuing(api):
    r = api('POST', '/bills', doc(lines=[{**doc()['lines'][0], 'discount': 5}])).json
    assert r['lines'][0]['discount'] == 5 and r['totals']['taxable'] == 950
    r = api('POST', f"/bills/{r['id']}/issue").json
    assert r['totals']['grand'] == 1121 and r['lines'][0]['discountAmt'] == 50
    copied = api('POST', f"/bills/{r['id']}/copy", {}).json['id']
    assert api('GET', f'/bills/{copied}').json['totals']['grand'] == 1121


def test_invoice_discount_is_shared_across_rates(api):
    line = doc()['lines'][0]
    lines = [{**line, 'rate': 100}, {**line, 'rate': 50, 'gstRate': 5}]           # 1000 at 18% and 500 at 5%
    r = issue(api, lines=lines, invoiceDiscount=150, invoiceDiscountType='amt').json
    assert [l['taxable'] for l in r['lines']] == [900, 450]
    assert (r['totals']['discount'], r['totals']['invoiceDiscount'], r['totals']['tax']) == (150, 150, 184.5)
    assert api('GET', f"/bills/{r['id']}/pdf").data[:4] == b'%PDF'
    # A full credit note cancels it exactly, and half the quantity credits half.
    note = api('GET', '/bills/' + api('POST', f"/bills/{r['id']}/copy", {'to': 'credit_note'}).json['id']).json
    assert note['totals']['grand'] == r['totals']['grand']
    half = [{**l, 'qty': l['qty'] / 2} for l in note['lines']]
    t = api('POST', '/bills/compute', {**note, 'lines': half}).json['totals']
    assert t['taxable'] == 675
    # Uneven splits still add up to the paisa.
    three = [{**line, 'qty': 1, 'rate': 33.33}] * 3
    t = api('POST', '/bills/compute', doc(lines=three, invoiceDiscount=10, invoiceDiscountType='amt')).json['totals']
    assert (t['discount'], t['taxable']) == (10, 89.99)
    assert 'more than the invoice' in errors(issue(api, invoiceDiscount=5000, invoiceDiscountType='amt'))
    assert api('POST', '/bills', doc(invoiceDiscount=101)).status_code == 400


def test_line_discount_in_rupees(api):
    line = {**doc()['lines'][0], 'discount': 250, 'discountType': 'amt'}
    assert issue(api, lines=[line]).json['totals']['taxable'] == 750


def test_customer_outstanding(api):
    c = api('POST', '/customers', doc()['buyer']).json
    a = issue(api, customerId=c['id']).json
    issue(api, customerId=c['id'])
    api('POST', f"/bills/{a['id']}/payments", {'amount': 180})
    assert api('GET', '/customers').json['customers'][0]['outstanding'] == 2180


def challan(api, customer, issue_it=True, **over):
    line = {**doc()['lines'][0], 'kind': 'goods', 'hsn': '7318', 'unit': 'KGS'}
    r = api('POST', '/bills', doc(docType='delivery_challan', customerId=customer, **{'challanReason': 'Supply, invoice to follow', 'lines': [line], **over}))
    return api('POST', f"/bills/{r.json['id']}/issue") if issue_it else r


def test_challan_to_invoice(api, other):
    c = api('POST', '/customers', doc()['buyer']).json['id']
    a, b = challan(api, c).json, challan(api, c, docDate='2026-12-12').json
    assert (a['number'], a['title'], a['state'], a['totals']['grand'], a['balance']) == ('DC/26-27/0001', 'Delivery challan', 'to_invoice', 1180, 0)
    assert api('GET', f"/bills/{a['id']}/pdf?copies=all").data[:4] == b'%PDF'
    assert [x['number'] for x in api('GET', f'/bills/open-challans?customer={c}').json['challans']] == ['DC/26-27/0001', 'DC/26-27/0002']
    assert other('GET', f'/bills/open-challans?customer={c}').json['challans'] == []
    # Two challans on one invoice.
    i = api('POST', f"/bills/{a['id']}/copy", {'to': 'invoice'}).json['id']
    draft = api('GET', f'/bills/{i}').json
    assert draft['challans'] == [{'id': a['id'], 'number': 'DC/26-27/0001', 'date': '2026-12-10'}]
    second = {**b['lines'][0], 'challanId': b['id']}
    api('PUT', f'/bills/{i}', {**draft, 'challans': [{'id': a['id']}, {'id': b['id'], 'number': 'FAKE'}], 'lines': draft['lines'] + [second]})
    # A second draft for the same challan can exist, but only one can be issued.
    twin = api('POST', f"/bills/{a['id']}/copy", {'to': 'invoice'}).json['id']
    inv = api('POST', f'/bills/{i}/issue').json
    assert [x['number'] for x in inv['challans']] == ['DC/26-27/0001', 'DC/26-27/0002'] and inv['totals']['grand'] == 2360
    assert 'already on invoice INV/26-27/0001' in errors(api('POST', f'/bills/{twin}/issue'))
    a = api('GET', f"/bills/{a['id']}").json
    assert a['state'] == 'invoiced' and a['invoice']['number'] == 'INV/26-27/0001'
    assert api('POST', f"/bills/{a['id']}/copy", {'to': 'invoice'}).status_code == 409
    assert api('POST', f"/bills/{a['id']}/cancel", {'reason': 'x'}).status_code == 409
    assert api('GET', f'/bills/open-challans?customer={c}').json['challans'] == []
    # Challans are not sales: only the invoice counts.
    r = api('GET', '/reports/gstr1?period=2026-12').json
    assert r['summary'][0]['taxable'] == 2000 and len(r['b2b']) == 1
    assert [x['document'] for x in r['documents']] == ['Tax invoice', 'Delivery challan']
    d = api('GET', '/reports/dashboard').json
    assert d['outstanding'] == 2360 and d['toInvoice'] == 0
    # Cancelling the invoice frees the challans.
    api('POST', f"/bills/{inv['id']}/cancel", {'reason': 'x'})
    assert api('GET', f"/bills/{a['id']}").json['state'] == 'to_invoice'


def test_challan_rules(api, other):
    c = api('POST', '/customers', doc()['buyer']).json['id']
    job = challan(api, c, challanReason='Job work').json
    assert job['totals']['tax'] == 0 and job['totals']['taxable'] == 1000 and job['state'] == 'issued'
    # Tax comes back if job-work goods are sold after all.
    i = api('POST', f"/bills/{job['id']}/copy", {'to': 'invoice'}).json['id']
    assert api('GET', f'/bills/{i}').json['totals']['tax'] == 180
    assert 'why the goods' in errors(challan(api, c, challanReason=''))
    line = {**doc()['lines'][0], 'kind': 'goods', 'hsn': ''}
    assert 'HSN' in errors(challan(api, c, lines=[line]))
    assert 'value of the goods' in errors(challan(api, c, lines=[{**line, 'hsn': '7318', 'rate': 0}]))
    d = challan(api, c, issue_it=False).json
    assert api('POST', f"/bills/{d['id']}/copy", {'to': 'invoice'}).status_code == 409
    # Someone else's challan, or one for another customer, cannot be attached.
    r = other('POST', '/bills', doc(challans=[{'id': job['id']}])).json
    assert r['challans'] == []
    x = api('POST', '/bills', doc(customerId='', challans=[{'id': job['id']}])).json['id']
    assert 'another customer' in errors(api('POST', f'/bills/{x}/issue'))


def test_composition_dealer_gets_bill_of_supply(api):
    api('PUT', '/business', {**BUSINESS, 'registration': 'composition'})
    r = issue(api)
    assert r.json['docType'] == 'bill_of_supply' and r.json['totals']['tax'] == 0
    assert 'not eligible to collect tax' in r.json['declarations'][0]


def test_payments_and_credit_notes(api):
    a = issue(api, dueDate='2026-12-11').json
    p = f"/bills/{a['id']}/payments"
    assert api('POST', p, {'amount': 1180.01}).status_code == 400
    assert api('POST', p, {'amount': 'NaN'}).status_code == 400
    r = api('POST', p, {'amount': 500, 'mode': 'UPI'})
    assert r.json['balance'] == 680
    note = api('POST', f"/bills/{a['id']}/copy", {'to': 'credit_note'}).json['id']
    n = api('GET', f'/bills/{note}').json
    assert n['original']['number'] == a['number']
    assert 'reason' in errors(api('POST', f'/bills/{note}/issue'))
    line = {**n['lines'][0], 'qty': 2}
    api('PUT', f'/bills/{note}', {**n, 'reason': 'Sales return', 'lines': [line]})
    n = api('POST', f'/bills/{note}/issue').json
    assert n['number'] == 'CN/26-27/0001' and n['totals']['grand'] == 236
    a = api('GET', f"/bills/{a['id']}").json
    assert a['balance'] == 444
    big = api('POST', f"/bills/{a['id']}/copy", {'to': 'credit_note'}).json['id']
    api('PUT', f'/bills/{big}', {**api('GET', f'/bills/{big}').json, 'reason': 'Sales return'})
    assert 'cannot exceed' in errors(api('POST', f'/bills/{big}/issue'))
    assert api('POST', p, {'amount': 444}).json['state'] == 'paid'
    assert api('POST', f"/bills/{a['id']}/cancel", {'reason': 'x'}).status_code == 409


def test_accounts_are_separate(api, other):
    a = issue(api).json['id']
    for method, path in (('GET', ''), ('PUT', ''), ('DELETE', ''), ('POST', '/issue'), ('POST', '/cancel'), ('GET', '/pdf'), ('POST', '/payments'), ('POST', '/copy')):
        body = doc() if method == 'PUT' else {'reason': 'x', 'amount': 1}
        assert other(method, f'/bills/{a}{path}', body).status_code == 404, path
    c = api('POST', '/customers', {'name': 'Asha', 'type': 'unregistered'}).json['id']
    assert other('PUT', f'/customers/{c}', {'name': 'Eve'}).status_code == 404
    assert other('DELETE', f'/customers/{c}').status_code == 404
    assert other('GET', '/customers').json['customers'] == [] and other('GET', '/bills').json['count'] == 0


def test_numbering_can_continue_from_another_system(api):
    assert api('PUT', '/business', {**BUSINESS, 'nextInvoice': 48}).json['nextInvoice'] == 48
    if gst.financial_year('2026-12-10') == api('GET', '/business').json['fy']:
        assert issue(api).json['number'] == 'INV/26-27/0048'
        assert api('PUT', '/business', {**BUSINESS, 'nextInvoice': 10}).status_code == 400


def test_outstanding_per_customer_and_draft_counts(api):
    c = api('POST', '/customers', doc()['buyer']).json['id']
    a = issue(api, customerId=c).json
    b = issue(api, customerId=c).json
    api('POST', f"/bills/{a['id']}/payments", {'amount': 180})
    api('POST', f"/bills/{b['id']}/copy", {'to': 'credit_note'})  # a draft note changes nothing yet
    assert api('GET', '/customers').json['customers'][0]['outstanding'] == 2180
    api('POST', f"/bills/{b['id']}/cancel", {'reason': 'x'})
    assert api('GET', '/customers').json['customers'][0]['outstanding'] == 1000
    d = api('GET', '/reports/dashboard').json
    assert d['drafts'] == {'invoices': 0, 'challans': 0, 'quotations': 0, 'notes': 1} and d['outstanding'] == 1000


# ---------- bills from the first version ----------

def test_old_bills_still_open(api):
    old = {'user': 'one@example.com', 'invoiceNumber': 'INV-20260701-0042', 'company': 'Ashok Forge', 'customer': 'Ravi',
           'customerGST': '', 'ourGST': '33X', 'invoiceDate': '2026-07-01', 'dueDate': '', 'items': [
               {'product': 'Tempering', 'qty': 2, 'unit': 'kg', 'price': 50, 'gst': 18, 'cgst': 9, 'sgst': 9, 'amount': 100}],
           'subtotal': 100, 'cgst': 9, 'sgst': 9, 'gstTotal': 18, 'grandTotal': 118, 'created_at': now()}
    _id = db.bills.insert_one(dict(old)).inserted_id
    draft = db.bills.insert_one({k: v for k, v in old.items() if k != 'invoiceDate'} | {'date': '2026-07-02'}).inserted_id
    b = api('GET', f'/bills/{_id}').json
    assert (b['number'], b['totals']['grand'], b['balance'], b['buyer']['name']) == ('INV-20260701-0042', 118, 118, 'Ashok Forge')
    assert api('GET', f'/bills/{_id}/pdf').data[:4] == b'%PDF'
    assert api('POST', f'/bills/{_id}/payments', {'amount': 118}).json['state'] == 'paid'
    assert api('GET', '/reports/gstr1?period=2026-07').json['legacy'] == 1
    new = api('POST', f'/bills/{_id}/copy', {}).json['id']
    assert api('GET', f'/bills/{new}').json['totals']['grand'] == 118
    assert api('DELETE', f'/bills/{draft}').status_code == 200
    kept = db.bills.find_one({'_id': _id})
    assert all(kept[k] == old[k] for k in old if k != 'created_at')


# ---------- reports ----------

def test_gstr1(api):
    line = doc()['lines'][0]
    goods = {**line, 'kind': 'goods', 'hsn': '7318', 'unit': 'KGS'}
    addr = {'line': 'MG Road', 'stateCode': '29'}
    person = {'name': 'Asha', 'type': 'unregistered', 'billing': addr}
    a = issue(api).json                                                                        # B2B 1000 + 180
    issue(api, buyer=person, placeOfSupply='29', lines=[{**goods, 'rate': 10000}])             # B2CL 118000
    issue(api, buyer=person, placeOfSupply='29', lines=[{**goods, 'rate': 8000}])              # B2CS 94400
    issue(api, buyer=person, lines=[goods])                                                    # B2CS local
    api('PUT', '/business', {**BUSINESS, 'lut': 'AD330326000001X'})
    issue(api, supplyType='export_lut', buyer={'name': 'Acme', 'type': 'overseas', 'billing': {'line': '1 Main St', 'country': 'USA'}})
    x = issue(api).json
    api('POST', f"/bills/{x['id']}/cancel", {'reason': 'x'})
    note = api('POST', f"/bills/{a['id']}/copy", {'to': 'credit_note'}).json['id']
    n = api('GET', f'/bills/{note}').json
    api('PUT', f'/bills/{note}', {**n, 'docDate': '2026-12-12', 'reason': 'Sales return', 'lines': [{**line, 'qty': 1}]})
    assert api('POST', f'/bills/{note}/issue').status_code == 200
    r = api('GET', '/reports/gstr1?period=2026-12').json
    assert [len(r[k]) for k in ('b2b', 'b2cl', 'b2cs', 'exp', 'cdnr', 'cdnur')] == [1, 1, 2, 1, 1, 0]
    assert r['summary'][0]['taxable'] == 1000 + 100000 + 80000 + 1000 - 100
    assert r['summary'][0]['igst'] == 32400 and r['summary'][0]['cgst'] == 90 + 90 - 9
    assert r['summary'][1]['taxable'] == 1000
    assert r['documents'][0] == {'document': 'Tax invoice', 'from': 'INV/26-27/0001', 'to': 'INV/26-27/0006', 'total': 6, 'cancelled': 1, 'net': 5}
    assert sum(h['taxable'] for h in r['hsn']) == sum(s['taxable'] for s in r['summary'])
    assert 'B2B' in {h['segment'] for h in r['hsn']}
    for section in ('b2b', 'hsn', 'documents', 'exempt'):
        assert api('GET', f'/reports/gstr1/{section}.csv?period=2026-12').status_code == 200
    d = api('GET', '/reports/dashboard').json
    assert d['any'] and len(d['months']) == 12


def test_csv_cannot_carry_formulas(api):
    buyer = doc()['buyer'] | {'name': '=HYPERLINK("http://x")'}
    issue(api, buyer=buyer)
    assert "'=HYPERLINK" in api('GET', '/reports/register.csv?period=2026-12').data.decode()


def test_pdf_and_logo(api):
    a = issue(api, lines=[doc()['lines'][0]] * 60).json
    assert api('GET', f"/bills/{a['id']}/pdf?copies=all").data[:4] == b'%PDF'
    assert api('PUT', '/business', {**BUSINESS, 'logo': 'data:image/png;base64,AAAA'}).status_code == 400
    assert api('PUT', f"/bills/{a['id']}/compliance", {'irn': 'zz'}).status_code == 400
    r = api('PUT', f"/bills/{a['id']}/compliance", {'irn': 'a' * 64, 'qr': 'x' * 900, 'ewayBillNo': '1234 5678 9012'})
    assert r.json['ewayBillNo'] == '123456789012'
    assert api('GET', f"/bills/{a['id']}/pdf").data[:4] == b'%PDF'
    assert api('GET', f'/bills/{ObjectId()}').status_code == 404


# ---------- found while testing before launch ----------

def together(api, paths, body=None):
    with ThreadPoolExecutor(len(paths)) as pool:
        return sorted(r.status_code for r in pool.map(lambda p: api('POST', p, body), paths))


def test_actions_at_the_same_moment(api):
    c = api('POST', '/customers', doc()['buyer']).json['id']
    ch = challan(api, c).json['id']
    drafts = [api('POST', f'/bills/{ch}/copy', {'to': 'invoice'}).json['id'] for _ in range(4)]
    assert together(api, [f'/bills/{i}/issue' for i in drafts]) == [200, 422, 422, 422]
    inv = issue(api).json['id']
    notes = []
    for _ in range(4):
        n = api('GET', '/bills/' + api('POST', f'/bills/{inv}/copy', {'to': 'credit_note'}).json['id']).json
        api('PUT', f"/bills/{n['id']}", {**n, 'reason': 'Sales return'})
        notes.append(n['id'])
    assert together(api, [f'/bills/{i}/issue' for i in notes]) == [200, 422, 422, 422]
    a = issue(api).json['id']
    codes = together(api, [f'/bills/{a}/payments', f'/bills/{a}/cancel'], {'amount': 100, 'reason': 'x'})
    assert 409 in codes and codes[0] in (200, 201)
    assert db.locks.count_documents({}) == 0


def test_dates_must_make_sense(api):
    for day in ('0001-01-01', '1999-05-05', '9999-12-31'):
        assert api('POST', '/bills', doc(docDate=day)).status_code == 400
    a = issue(api).json['id']
    assert api('POST', f'/bills/{a}/payments', {'amount': 1, 'date': '2099-01-01'}).status_code == 400


def test_quotation_shows_its_invoice(api):
    q = issue(api, docType='quotation').json
    i = api('POST', f"/bills/{q['id']}/copy", {'to': 'invoice'}).json['id']
    inv = api('POST', f'/bills/{i}/issue').json
    assert inv['source']['number'] == 'QTN/26-27/0001'
    q = api('GET', f"/bills/{q['id']}").json
    assert (q['state'], q['invoice']['number']) == ('invoiced', inv['number'])


def test_customer_safeguards(api):
    c = api('POST', '/customers', doc()['buyer']).json['id']
    assert api('POST', '/customers', doc()['buyer']).status_code == 409
    issue(api, customerId=c)
    assert api('DELETE', f'/customers/{c}').status_code == 409
    wrong = {**doc()['buyer'], 'billing': {**doc()['buyer']['billing'], 'stateCode': '29'}}
    assert 'Check which one' in ' '.join(issue(api, buyer=wrong).json['warnings'])


def test_export_holds_only_own_data(api, other):
    issue(api)
    mine = api('GET', '/export')
    assert mine.status_code == 200 and len(mine.json['bills']) == 1 and 'password' not in mine.data.decode()
    assert other('GET', '/export').json['bills'] == []


def test_pdf_with_indian_scripts_and_fine_rates(api):
    from utils.generate_invoice import price
    assert [price(x) for x in (85.5, 0.0355, 1234.5678, 0.01, 2.675)] == ['85.50', '0.0355', '1,234.5678', '0.01', '2.675']
    buyer = {**doc()['buyer'], 'name': 'காவேரி டூல்ஸ் राम ट्रेडर्स & Co <b>'}
    a = issue(api, buyer=buyer).json
    assert api('GET', f"/bills/{a['id']}/pdf").data[:4] == b'%PDF'


def test_business_state_must_match_gstin(api):
    other = '29' if BUSINESS['gstin'][:2] != '29' else '27'
    r = api('PUT', '/business', {**BUSINESS, 'stateCode': other})
    assert r.status_code == 400 and 'Correct the GSTIN or the state' in r.json['error']
    r = api('PUT', '/business', {**BUSINESS, 'stateCode': ''})
    assert r.status_code == 200 and r.json['stateCode'] == BUSINESS['gstin'][:2]
