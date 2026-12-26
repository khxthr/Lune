"""Invoice PDF with real, selectable text. Same content as the on-screen document."""
import base64
import io
import re
from pathlib import Path
from urllib.parse import quote, urlencode
from xml.sax.saxutils import escape

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, PageBreak,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)

from utils import gst

ASSETS = Path(__file__).resolve().parent.parent / 'assets'
pdfmetrics.registerFont(TTFont('Lune', str(ASSETS / 'SchibstedGrotesk-Regular.ttf')))
pdfmetrics.registerFont(TTFont('Lune-Bold', str(ASSETS / 'SchibstedGrotesk-Bold.ttf')))
# Indian scripts in names and descriptions. Joining letters correctly needs uharfbuzz.
SCRIPTS = [(re.compile('[\u0b80-\u0bff][\u0b80-\u0bff\u200c\u200d ]*'), 'Tamil'),
           (re.compile('[\u0900-\u097f][\u0900-\u097f\u200c\u200d ]*'), 'Devanagari')]
try:
    import uharfbuzz  # noqa: F401
    SHAPING = 1
except ImportError:
    SHAPING = 0
for _, script in SCRIPTS:
    pdfmetrics.registerFont(TTFont(script, str(ASSETS / f'NotoSans{script}.ttf'), **({'shapable': True} if SHAPING else {})))
pdfmetrics.registerFontFamily('Lune', normal='Lune', bold='Lune-Bold', italic='Lune', boldItalic='Lune-Bold')

INK, SOFT, LINE, JADE, TINT = (HexColor(c) for c in ('#10261F', '#52665E', '#D5DEDA', '#0B7A55', '#F1F6F4'))
WIDTH = A4[0] - 28 * mm
COPIES = {'goods': ['Original for recipient', 'Duplicate for transporter', 'Triplicate for supplier'],
          'service': ['Original for recipient', 'Duplicate for supplier']}


CHALLAN_COPIES = ['Original for consignee', 'Duplicate for transporter', 'Triplicate for consigner']


def _style(size=8.5, bold=False, color=INK, align=0, lead=1.35):
    return ParagraphStyle('s', fontName='Lune-Bold' if bold else 'Lune', fontSize=size, leading=size * lead,
                          textColor=color, alignment=align, splitLongWords=1)


BODY, SMALL, BOLD = _style(), _style(7.5, color=SOFT), _style(bold=True)
RIGHT, RBOLD, HEAD, RHEAD = _style(align=TA_RIGHT), _style(bold=True, align=TA_RIGHT), \
    _style(7.5, color=SOFT), _style(7.5, color=SOFT, align=TA_RIGHT)


def inr(value, symbol=False):
    """Indian digit grouping: 12,34,567.00"""
    sign, value = ('-' if value < 0 else ''), f'{abs(value):.2f}'
    whole, paise = value.split('.')
    head, tail = whole[:-3], whole[-3:]
    while head:
        tail, head = head[-2:] + ',' + tail, head[:-2]
    return f"{sign}{'₹' if symbol else ''}{tail}.{paise}"


def price(value):
    """A rate, with up to 4 decimals when it has them."""
    extra = f'{value:.4f}'[-2:].rstrip('0')
    return inr(int(value * 100 + 1e-6) / 100) + extra if extra else inr(value)


def day(iso):
    names = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
    try:
        y, m, d = iso.split('-')
        return f'{d} {names[int(m) - 1]} {y}'
    except (ValueError, IndexError):
        return iso or ''


def P(text, style=BODY):
    text = escape(str(text or '')).replace('\n', '<br/>')
    for pattern, font in SCRIPTS:
        if pattern.search(text):
            text = pattern.sub(lambda m: f'<font name="{font}">{m[0]}</font>', text)
            style = ParagraphStyle('i', parent=style, shaping=SHAPING)
    return Paragraph(text, style)


def _qr(data, size):
    code = QrCodeWidget(data, barLevel='L' if len(data) > 300 else 'M', barBorder=0)
    x0, y0, x1, y1 = code.getBounds()
    drawing = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
    drawing.add(code)
    return drawing


def _place(a):
    state = gst.STATES.get(a.get('stateCode', ''), '')
    tail = ', '.join(x for x in (a.get('city'), f"{state} {a.get('pincode') or ''}".strip()) if x)
    if a.get('country', 'India') != 'India':
        tail = ', '.join(x for x in (tail, a['country']) if x)
    return [x for x in (a.get('address') or a.get('line'), tail) if x]


def _state(code):
    return f'{gst.STATES[code]} ({code})' if code in gst.STATES else 'Outside India (96)' if code == '96' else ''


def upi_link(doc):
    s = doc['seller']
    if not s.get('upi') or doc.get('balance', 0) <= 0 or doc['supplyType'].startswith('export'):
        return ''
    return 'upi://pay?' + urlencode({'pa': s['upi'], 'pn': s.get('tradeName') or s['legalName'],
                                     'am': f"{doc['balance']:.2f}", 'cu': 'INR', 'tn': doc['number']},
                                    quote_via=quote, safe='@')


def _content(doc, copy):
    s, b, t = doc['seller'], doc['buyer'], doc['totals']
    out = []

    # Supplier and document title
    name = s.get('legalName') or 'Your business name'
    supplier = []
    if s.get('logo'):
        try:
            raw = io.BytesIO(base64.b64decode(s['logo'].split(',', 1)[1]))
            w, h = ImageReader(raw).getSize()
            k = min(42 * mm / w, 16 * mm / h)
            raw.seek(0)
            supplier += [Image(raw, w * k, h * k, hAlign='LEFT'), Spacer(1, 5)]
        except Exception:
            pass
    supplier.append(P(name, _style(13, True, lead=1.2)))
    if s.get('tradeName') and s['tradeName'] != name:
        supplier.append(P(s['tradeName']))
    if s.get('tagline'):
        supplier.append(P(s['tagline'], SMALL))
    supplier += [P(x) for x in _place(s)]
    if s.get('gstin'):
        supplier.append(Paragraph(f"GSTIN <b>{escape(s['gstin'])}</b>", BODY))
    contact = '  '.join(x for x in (s.get('phone'), s.get('email')) if x)
    if contact:
        supplier.append(P(contact, SMALL))

    heading = [P(doc['title'], _style(17, True, JADE, TA_RIGHT, 1.15)), Spacer(1, 3)]
    if copy:
        heading.append(P(copy, RHEAD))
    if doc['status'] == 'cancelled':
        heading.append(P('CANCELLED', _style(12, True, HexColor('#B3261E'), TA_RIGHT)))
    if doc['status'] == 'draft':
        heading.append(P('Draft, not issued', _style(9, True, HexColor('#8A5A00'), TA_RIGHT)))
    out.append(Table([[supplier, heading]], colWidths=[WIDTH * .6, WIDTH * .4], style=[
        ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0)]))
    out.append(Spacer(1, 9))

    # Facts
    note, challan = doc['docType'] in gst.NOTES, doc['docType'] == gst.CHALLAN
    challans = '\n'.join([f"{c['number']}, {day(c['date'])}" for c in doc.get('challans') or []] + [x for x in [doc.get('dcNo')] if x])
    facts = [('Number', doc.get('number') or 'Given on issue'), ('Date', day(doc['docDate'])), ('Due date', day(doc.get('dueDate'))),
             ('Place of supply', _state(doc.get('placeOfSupply'))),
             ('Reverse charge', '' if doc['docType'] in gst.NON_SUPPLY or doc.get('legacy') or s.get('registration') == 'unregistered'
              else 'Yes' if doc['reverseCharge'] else 'No'),
             ('Original invoice', f"{doc['original'].get('number')}, {day(doc['original'].get('date'))}" if note else ''),
             ('Reason', doc.get('reason')), ('Customer order no.', doc.get('poNumber')), ('Reason for sending', doc.get('challanReason')), ('Invoice', (doc.get('invoice') or {}).get('number')),
             ('Quotation', (doc.get('source') or {}).get('number')), ('Delivery challan', challans),
             ('Payment terms', doc.get('paymentTerms')), ('E-way bill', doc.get('ewayBillNo')),
             ('Vehicle', doc.get('vehicleNo')), ('Transporter', doc.get('transporter'))]
    cells = [[P(k, HEAD), P(v, BOLD)] for k, v in facts if v]
    while len(cells) % 4:
        cells.append('')
    out.append(Table([cells[i:i + 4] for i in range(0, len(cells), 4)], colWidths=[WIDTH / 4] * 4, style=[
        ('BACKGROUND', (0, 0), (-1, -1), TINT), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8), ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 6)]))
    out.append(Spacer(1, 9))

    # Buyer
    def party(label, address, who=True):
        block = [P(label, HEAD)]
        if who:
            block.append(P(b['name'], _style(10, True)))
            if b.get('contact'):
                block.append(P(b['contact']))
        block += [P(x) for x in _place(address)]
        code = address.get('stateCode')
        if code:
            block.append(P(f'State code {code}', SMALL))
        if who:
            if b.get('gstin'):
                block.append(Paragraph(f"GSTIN <b>{escape(b['gstin'])}</b>", BODY))
            contact = '  '.join(x for x in (b.get('phone'), b.get('email')) if x)
            if contact:
                block.append(P(contact, SMALL))
        return block
    ship = party('Deliver to', b['shipping'], False) if b.get('shipping') else ''
    out.append(Table([[party('Consignee' if challan else 'Bill to', b['billing']), ship]], colWidths=[WIDTH / 2] * 2, style=[
        ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0)]))
    out.append(Spacer(1, 9))

    # Items
    value_word = 'Taxable value' if challan else 'Amount'
    taxed = t['tax'] > 0 or any(l.get('appliedGst') for l in doc['lines'])
    disc = t['discount'] > 0
    head = ['#', 'Item', 'HSN/SAC', 'Qty', 'Rate'] + (['Discount'] if disc else []) + \
        ['Taxable value' if taxed else value_word] + (['GST'] if taxed else []) + (['Total'] if taxed else [])
    rows = [[P(h, HEAD if i < 3 else RHEAD) for i, h in enumerate(head)]]
    for i, l in enumerate(doc['lines'], 1):
        item = [P(l['description'], BOLD)] + ([P(l['details'], SMALL)] if l.get('details') else [])
        if l.get('taxability') != 'taxable' and not doc.get('legacy'):
            item.append(P(gst.TAXABILITY[l['taxability']], SMALL))
        qty = f"{l['qty']:.3f}".rstrip('0').rstrip('.')
        tax = l['cgst'] + l['sgst'] + l['igst'] + l['cess']
        gst_cell = [P(inr(tax), RIGHT), P(f"{l['appliedGst']:g}%" + (f" + {l['appliedCess']:g}% cess" if l.get('appliedCess') else ''), RHEAD)]
        rows.append([P(i, SMALL), item, P(l['hsn']), P(f"{qty} {l['unit']}", RIGHT), P(price(l['rate']), RIGHT)]
                    + ([P(inr(l['discountAmt']), RIGHT)] if disc else []) + [P(inr(l['taxable']), RIGHT)]
                    + ([gst_cell, P(inr(l['total']), RIGHT)] if taxed else []))
    widths = [7, 0, 17, 20, 19] + ([17] if disc else []) + [23] + ([20, 23] if taxed else [])
    widths = [w * mm for w in widths]
    widths[1] = WIDTH - sum(widths)
    out.append(Table(rows, colWidths=widths, repeatRows=1, style=[
        ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LINEBELOW', (0, 0), (-1, 0), .9, INK), ('LINEBELOW', (0, 1), (-1, -1), .4, LINE),
        ('LEFTPADDING', (0, 0), (-1, -1), 3), ('RIGHTPADDING', (0, 0), (-1, -1), 3),
        ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]))
    out.append(Spacer(1, 8))

    # Totals beside the tax table
    ut = 'UTGST' if doc.get('ut') else 'SGST'
    money = [('Before discount', t['gross']), ('Discount', -t['discount'])] if disc and not doc.get('taxInclusive') else []
    money.append(('Taxable value' if taxed else value_word, t['taxable']))
    if doc.get('interState'):
        money += [('IGST', t['igst'])] if taxed else []
    elif taxed:
        money += [('CGST', t['cgst']), (ut, t['sgst'])]
    if t['cess']:
        money.append(('Cess', t['cess']))
    if doc['reverseCharge'] and taxed:
        money.append(('Tax payable by customer', -t['tax']))
    if t['roundOff']:
        money.append(('Round off', t['roundOff']))
    total_rows = [[P(k), P(inr(v), RIGHT)] for k, v in money]
    total_rows.append([P('Total', _style(11, True)), P(inr(t['grand'], True), _style(11, True, align=TA_RIGHT))])
    n = len(total_rows) - 1
    for k, v in (('Received', doc.get('paid')), ('Credited', doc.get('credited'))):
        if v:
            total_rows.append([P(k), P('-' + inr(v), RIGHT)])
    if (doc.get('paid') or doc.get('credited')) and doc['status'] == 'issued':
        total_rows.append([P('Balance due', BOLD), P(inr(doc['balance'], True), RBOLD)])
    totals = Table(total_rows, colWidths=[36 * mm, 34 * mm], style=[
        ('LINEABOVE', (0, n), (-1, n), .9, INK), ('LINEBELOW', (0, n), (-1, n), .9, INK), ('RIGHTPADDING', (0, 0), (-1, -1), 3),
        ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 4)])

    left = [P('Amount in words', HEAD), P(doc['words'], BOLD)]
    if taxed and doc.get('taxTable'):
        cols = ['HSN/SAC', 'Taxable'] + (['IGST'] if doc['interState'] else ['CGST', ut]) + (['Cess'] if t['cess'] else [])
        data = [[P(c, HEAD if i == 0 else RHEAD) for i, c in enumerate(cols)]]
        tiny, rtiny = _style(7.5), _style(7.5, align=TA_RIGHT)
        for r in doc['taxTable']:
            half = f"{r['rate'] / 2:g}%"
            parts = [f"{inr(r['igst'])} ({r['rate']:g}%)"] if doc['interState'] else \
                [f"{inr(r['cgst'])} ({half})", f"{inr(r['sgst'])} ({half})"]
            data.append([P(r['hsn'] or 'None', tiny), P(inr(r['taxable']), rtiny)] + [P(x, rtiny) for x in parts]
                        + ([P(inr(r['cess']), rtiny)] if t['cess'] else []))
        lw = WIDTH - 78 * mm
        first = 17 * mm
        left += [Spacer(1, 7), Table(data, colWidths=[first] + [(lw - first) / (len(cols) - 1)] * (len(cols) - 1), repeatRows=1, style=[
            ('LINEBELOW', (0, 0), (-1, -1), .4, LINE), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 2),
            ('TOPPADDING', (0, 0), (-1, -1), 2.5), ('BOTTOMPADDING', (0, 0), (-1, -1), 3)])]
    pair = Table([[left, totals]], colWidths=[WIDTH - 72 * mm, 72 * mm], style=[
        ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0)])
    # A very long tax table cannot sit in one unbreakable row, so it is placed underneath instead.
    if len(doc.get('taxTable') or []) > 12:
        out += [Table([['', totals]], colWidths=[WIDTH - 72 * mm, 72 * mm]), *left]
    else:
        out.append(pair)
    out.append(Spacer(1, 8))

    for line in doc['declarations']:
        out.append(P(line, _style(8, True)))
    if doc['reverseCharge']:
        out.append(P('Tax on this supply is payable by the recipient under reverse charge.', _style(8, True)))
    irn = doc.get('irn') or {}
    if irn.get('irn'):
        text = [P('E-invoice', BOLD), P(f"IRN {irn['irn']}", SMALL),
                P('  '.join(x for x in (f"Ack no. {irn['ackNo']}" if irn.get('ackNo') else '', day(irn.get('ackDate'))) if x), SMALL)]
        try:
            code = _qr(irn['qr'], 30 * mm) if irn.get('qr') else ''
        except Exception:
            code = ''
        out.append(Table([[text, code]], colWidths=[WIDTH - 34 * mm, 34 * mm],
                         style=[('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0)]))
    for label, value in (('Notes', doc.get('notes')), ('Terms', doc.get('terms'))):
        if value:
            out += [Spacer(1, 5), P(label, HEAD), P(value)]
    out.append(Spacer(1, 10))

    # Payment details and signature
    bank = []
    if challan:
        bank = [P('Received in good condition', HEAD), Spacer(1, 15 * mm), P('Receiver’s signature, name and date', SMALL)]
    elif doc['docType'] != 'credit_note':
        pairs = [('Bank', s.get('bankName')), ('Account name', s.get('accountName')), ('Account no.', s.get('accountNumber')),
                 ('IFSC', s.get('ifsc')), ('UPI', s.get('upi'))]
        if any(v for _, v in pairs):
            bank = [P('Pay to', HEAD)] + [Paragraph(f'{k} <b>{escape(v)}</b>', BODY) for k, v in pairs if v]
    link = upi_link(doc)
    code = [_qr(link, 24 * mm), Spacer(1, 2), P('Scan to pay by UPI', SMALL)] if link else ''
    sign = [P(f'For {name}', RIGHT), Spacer(1, 15 * mm), P(s.get('signatory') or '', RBOLD), P('Authorised signatory', RHEAD)]
    if doc.get('legacy'):
        sign = [P('Computer-generated bill', RHEAD)]
    out.append(KeepTogether(Table([[bank, code, sign]], colWidths=[WIDTH * .42, WIDTH * .23, WIDTH * .35], style=[
        ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('LINEABOVE', (0, 0), (-1, 0), .4, LINE), ('TOPPADDING', (0, 0), (-1, -1), 8)])))
    return out


def build_pdf(doc, copies=1):
    buffer = io.BytesIO()
    number = doc.get('number') or 'Draft'

    def footer(canvas, _):
        canvas.setFont('Lune', 7)
        canvas.setFillColor(SOFT)
        canvas.drawString(14 * mm, 9 * mm, f"{doc['title']} {number}")
        canvas.drawRightString(A4[0] - 14 * mm, 9 * mm, f'Page {canvas.getPageNumber()}')

    template = BaseDocTemplate(buffer, pagesize=A4, title=f"{doc['title']} {number}",
                               author=doc['seller'].get('legalName') or 'Lune')
    template.addPageTemplates(PageTemplate('page', [Frame(14 * mm, 15 * mm, WIDTH, A4[1] - 28 * mm, 0, 0, 0, 0)], onPage=footer))
    story = []
    if copies > 1:
        goods = any(l.get('kind') == 'goods' for l in doc['lines'])
        labels = CHALLAN_COPIES if doc['docType'] == gst.CHALLAN else COPIES['goods' if goods else 'service']
        for i, label in enumerate(labels):
            story += ([PageBreak()] if i else []) + _content(doc, label)
    else:
        story = _content(doc, 'Original for recipient' if doc['docType'] in ('invoice', 'bill_of_supply')
                         and doc['status'] == 'issued' else '')
    template.build(story)
    return buffer.getvalue()
