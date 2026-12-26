"""Dashboard figures, GST return summaries and CSV exports."""
import csv
import io
import re
from datetime import date

from flask import Blueprint, Response, g, request

from middleware.auth_middleware import login_required
from models import bill_model as bills
from utils import gst
from utils.http import ApiError, text, today

bp = Blueprint('reports', __name__, url_prefix='/api/reports')
KEYS = ('taxable', 'igst', 'cgst', 'sgst', 'cess')
SUPPLY_DOCS = ('invoice', 'bill_of_supply') + gst.NOTES


def _sign(d):
    return -1 if d['docType'] == 'credit_note' else 1


def _month_back(day, n):
    y, m = int(day[:4]), int(day[5:7]) - n
    while m < 1:
        y, m = y - 1, m + 12
    return f'{y}-{m:02d}'


@bp.get('/dashboard')
@login_required
def dashboard():
    docs, day = bills.load(g.email), today()
    issued = [d for d in docs if d['status'] == 'issued' and d['docType'] in SUPPLY_DOCS]
    month = day[:7]
    months = [_month_back(day, n) for n in range(11, -1, -1)]
    sales, received = dict.fromkeys(months, 0), dict.fromkeys(months, 0)
    for d in issued:
        if d['docDate'][:7] in sales:
            sales[d['docDate'][:7]] += _sign(d) * d['totals']['grand']
        for p in d.get('payments') or []:
            if p['date'][:7] in received:
                received[p['date'][:7]] += p['amount']
    ageing = {'Not due yet': 0, '1–30 days late': 0, '31–60 days late': 0, '61–90 days late': 0, 'Over 90 days late': 0}
    for d in docs:
        if d['balance'] > 0:
            late = (date.fromisoformat(day) - date.fromisoformat(d['dueDate'])).days if d.get('dueDate') else 0
            key = list(ageing)[0 if late <= 0 else 1 if late <= 30 else 2 if late <= 60 else 3 if late <= 90 else 4]
            ageing[key] += d['balance']
    tax = {k: round(sum(_sign(d) * d['totals'][k] for d in issued
                        if d['docDate'][:7] == month and not d['reverseCharge']), 2)
           for k in ('igst', 'cgst', 'sgst', 'cess')}
    recent = [{'id': str(d['_id']), 'number': d['number'], 'docType': d['docType'], 'customer': d['buyer']['name'],
               'docDate': d['docDate'], 'grand': d['totals']['grand'], 'balance': d['balance'], 'state': d['state']} for d in docs[:6]]
    groups = {'invoices': ('invoice', 'bill_of_supply'), 'challans': (gst.CHALLAN,), 'quotations': ('quotation', 'proforma'), 'notes': gst.NOTES}
    drafts = {k: sum(d['status'] == 'draft' and d['docType'] in v for d in docs) for k, v in groups.items()}
    return {
        'outstanding': round(sum(d['balance'] for d in docs), 2), 'openCount': sum(d['balance'] > 0 for d in docs),
        'overdue': round(sum(d['balance'] for d in docs if d['state'] == 'overdue'), 2),
        'overdueCount': sum(d['state'] == 'overdue' for d in docs),
        'received': round(received[month], 2), 'sales': round(sales[month], 2),
        'tax': tax, 'taxTotal': round(sum(tax.values()), 2),
        'months': [{'month': m, 'sales': round(sales[m], 2), 'received': round(received[m], 2)} for m in months],
        'ageing': [{'label': k, 'amount': round(v, 2)} for k, v in ageing.items()],
        'drafts': drafts, 'toInvoice': sum(d['state'] == 'to_invoice' for d in docs), 'recent': recent, 'any': bool(docs),
    }


def _period():
    p = text(request.args.get('period')) or today()[:7]
    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', p):
        raise ApiError('Choose a month.')
    return p


def _pos(code):
    return '96-Other Countries' if code == '96' else f"{code}-{gst.STATES.get(code, '')}" if code else ''


def _by_rate(d):
    rows = {}
    for l in d['lines']:
        if l['taxability'] != 'taxable':
            continue
        r = rows.setdefault(l['gstRate'], dict.fromkeys(KEYS, 0))
        for k in KEYS:
            r[k] += l[k]
    return sorted(rows.items())


def _original_value(d, index):
    """Value and place of supply that decide whether a note is reported as B2CL or B2CS."""
    o = index.get((d.get('original') or {}).get('id'))
    return o['totals']['grand'] if o else d['totals']['grand']


def gstr1(email, period):
    everything = bills.load(email)
    index = {str(d['_id']): d for d in everything}
    in_period = [d for d in everything if d['docDate'][:7] == period and d['docType'] in SUPPLY_DOCS]
    docs = [d for d in in_period if d['status'] == 'issued']
    s = {k: [] for k in ('b2b', 'b2cl', 'exp', 'cdnr', 'cdnur')}
    b2cs, hsn = {}, {}
    exempt = {'nil': [0, 0, 0, 0], 'exempt': [0, 0, 0, 0], 'nongst': [0, 0, 0, 0]}
    outward = {k: dict.fromkeys(KEYS, 0) for k in ('taxable', 'zero', 'nil', 'reverse', 'nongst')}

    for d in docs:
        sign, note, b2b = _sign(d), d['docType'] in gst.NOTES, bool(d['buyer']['gstin'])
        supply, export = d['supplyType'], d['supplyType'].startswith('export')
        inter, grand = d['interState'], d['totals']['grand']
        large = not b2b and inter and not export and \
            (_original_value(d, index) if note else grand) > 100000
        base = {'gstin': d['buyer']['gstin'], 'name': d['buyer']['name'], 'number': d['number'], 'date': d['docDate'],
                'value': grand, 'pos': _pos(d['placeOfSupply']), 'reverse': 'Y' if d['reverseCharge'] else 'N',
                'type': {'sez_pay': 'SEZ supplies with payment', 'sez_lut': 'SEZ supplies without payment',
                         'export_pay': 'WPAY', 'export_lut': 'WOPAY'}.get(supply, 'Regular B2B' if b2b else ''),
                'original': (d.get('original') or {}).get('number', '')}
        for rate, v in _by_rate(d):
            row = {**base, 'rate': rate, **v}
            if note and (b2b or large or export):
                s['cdnr' if b2b else 'cdnur'].append({**row, 'note': 'C' if sign < 0 else 'D'})
            elif b2b:
                s['b2b'].append(row)
            elif export:
                s['exp'].append(row)
            elif large:
                s['b2cl'].append(row)
            else:
                t = b2cs.setdefault((base['pos'], rate, inter), dict.fromkeys(KEYS, 0))
                for k in KEYS:
                    t[k] += sign * v[k]
        for l in d['lines']:
            unit = 'NA' if l['kind'] == 'service' else l['unit']
            h = hsn.setdefault(('B2B' if b2b else 'B2C', l['hsn'], unit, l['gstRate']),
                               {'qty': 0, 'value': 0, **dict.fromkeys(KEYS, 0)})
            h['qty'] += sign * (0 if unit == 'NA' else l['qty'])
            h['value'] += sign * (l['taxable'] + l['cgst'] + l['sgst'] + l['igst'] + l['cess'])
            for k in KEYS:
                h[k] += sign * l[k]
            kind = l['taxability']
            if kind != 'taxable':
                exempt[kind][(0 if b2b else 1) + (0 if inter else 2)] += sign * l['taxable']
            bucket = ('nongst' if kind == 'nongst' else 'zero' if supply != 'domestic' else 'nil' if kind != 'taxable'
                      or l['gstRate'] == 0 else 'reverse' if d['reverseCharge'] else 'taxable')
            for k in KEYS:
                outward[bucket][k] += sign * l[k]

    fix = lambda row: {k: round(v, 3 if k == 'qty' else 2) if isinstance(v, float) else v for k, v in row.items()}
    series = []
    challans = [d for d in everything if d['docDate'][:7] == period and d['docType'] == gst.CHALLAN]
    for kind in SUPPLY_DOCS + (gst.CHALLAN,):
        # Numbers given to notes and invoices are consecutive, so first and last describe the series.
        group = sorted((d for d in in_period + challans if d['docType'] == kind and d['status'] in ('issued', 'cancelled')),
                       key=lambda d: d['number'])
        if group:
            gone = sum(d['status'] == 'cancelled' for d in group)
            series.append({'document': gst.DOC_TYPES[kind]['label'], 'from': group[0]['number'], 'to': group[-1]['number'],
                           'total': len(group), 'cancelled': gone, 'net': len(group) - gone})
    names = ['Inter-state, registered', 'Inter-state, unregistered', 'Intra-state, registered', 'Intra-state, unregistered']
    result = {k: [fix(r) for r in v] for k, v in s.items()}
    result.update(
        period=period, documents=series,
        b2cs=[fix({'pos': p, 'rate': r, 'type': 'Inter-state' if i else 'Intra-state', **v}) for (p, r, i), v in sorted(b2cs.items())],
        hsn=[fix({'segment': seg, 'hsn': h, 'unit': u, 'rate': r, **v}) for (seg, h, u, r), v in sorted(hsn.items())],
        exempt=[{'supply': n, **{k: round(exempt[k][i], 2) for k in exempt}} for i, n in enumerate(names)],
        summary=[fix({'label': label, **outward[k]}) for k, label in (
            ('taxable', 'Taxable supplies (3.1a)'), ('zero', 'Zero-rated: export and SEZ (3.1b)'),
            ('nil', 'Nil-rated and exempt (3.1c)'), ('nongst', 'Non-GST supplies (3.1e)'),
            ('reverse', 'Sales where the customer pays the tax (reverse charge)'))],
        missingHsn=sum(not l['hsn'] for d in docs for l in d['lines']),
        legacy=sum(bool(d.get('legacy')) for d in docs))
    return result


@bp.get('/gstr1')
@login_required
def gstr1_view():
    return gstr1(g.email, _period())


TAX_COLS = [('rate', 'Rate'), ('taxable', 'Taxable Value'), ('igst', 'Integrated Tax'), ('cgst', 'Central Tax'),
            ('sgst', 'State/UT Tax'), ('cess', 'Cess Amount')]
DOC_COLS = [('number', 'Invoice Number'), ('date', 'Invoice date'), ('value', 'Invoice Value'), ('pos', 'Place Of Supply')]
SECTIONS = {
    'b2b': [('gstin', 'GSTIN/UIN of Recipient'), ('name', 'Receiver Name'), *DOC_COLS, ('reverse', 'Reverse Charge'),
            ('type', 'Invoice Type'), *TAX_COLS],
    'b2cl': [*DOC_COLS, *TAX_COLS],
    'b2cs': [('type', 'Type'), ('pos', 'Place Of Supply'), *TAX_COLS],
    'exp': [('type', 'Export Type'), *DOC_COLS, *TAX_COLS],
    'cdnr': [('gstin', 'GSTIN/UIN of Recipient'), ('name', 'Receiver Name'), ('number', 'Note Number'), ('date', 'Note Date'),
             ('note', 'Note Type'), ('original', 'Original Invoice'), ('pos', 'Place Of Supply'), ('reverse', 'Reverse Charge'),
             ('value', 'Note Value'), *TAX_COLS],
    'cdnur': [('number', 'Note Number'), ('date', 'Note Date'), ('note', 'Note Type'), ('original', 'Original Invoice'),
              ('pos', 'Place Of Supply'), ('value', 'Note Value'), *TAX_COLS],
    'hsn': [('segment', 'Segment'), ('hsn', 'HSN'), ('unit', 'UQC'), ('qty', 'Total Quantity'), ('value', 'Total Value'), *TAX_COLS],
    'exempt': [('supply', 'Description'), ('nil', 'Nil Rated Supplies'), ('exempt', 'Exempted'), ('nongst', 'Non-GST Supplies')],
    'documents': [('document', 'Nature of Document'), ('from', 'Sr. No. From'), ('to', 'Sr. No. To'),
                  ('total', 'Total Number'), ('cancelled', 'Cancelled'), ('net', 'Net Issued')],
}


def _csv(columns, rows, name):
    # A leading = + - or @ would run as a formula in Excel. Real negative numbers are not text.
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in '=+-@\t\r' and v else v
    f = io.StringIO()
    w = csv.writer(f)
    w.writerow([label for _, label in columns])
    w.writerows([[safe(r.get(k, '')) for k, _ in columns] for r in rows])
    return Response('\ufeff' + f.getvalue(), mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename="{name}.csv"'})


@bp.get('/gstr1/<section>.csv')
@login_required
def gstr1_csv(section):
    if section not in SECTIONS:
        raise ApiError('Not found.', 404)
    period = _period()
    return _csv(SECTIONS[section], gstr1(g.email, period)[section], f'gstr1-{section}-{period}')


@bp.get('/register.csv')
@login_required
def register():
    period = _period()
    rows = [{'type': gst.DOC_TYPES[d['docType']]['label'], 'number': d['number'], 'date': d['docDate'], 'name': d['buyer']['name'],
             'gstin': d['buyer']['gstin'], 'pos': _pos(d['placeOfSupply']), 'state': d['state'], 'paid': d['paid'],
             'balance': d['balance'], **{k: (0 if d['status'] == 'cancelled' else _sign(d) * d['totals'][k])
                                         for k in (*KEYS, 'discount', 'grand')}}
            for d in reversed(bills.load(g.email, lambda d: d['docDate'][:7] == period and d['docType'] in SUPPLY_DOCS
                                         and d['status'] in ('issued', 'cancelled')))]
    cols = [('type', 'Document'), ('number', 'Number'), ('date', 'Date'), ('name', 'Customer'), ('gstin', 'GSTIN'),
            ('pos', 'Place of supply'), ('discount', 'Discount'), ('taxable', 'Taxable value'), ('cgst', 'CGST'), ('sgst', 'SGST/UTGST'), ('igst', 'IGST'),
            ('cess', 'Cess'), ('grand', 'Total'), ('paid', 'Received'), ('balance', 'Outstanding'), ('state', 'Status')]
    return _csv(cols, rows, f'sales-register-{period}')
