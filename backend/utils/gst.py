"""GST rules: states, GSTIN checks, tax calculation, and what an invoice must contain.

Sources: CGST Rules 2017, rules 46, 46A, 49 and 53; IGST Act 2017, sections 7, 8 and 16.
All arithmetic uses Decimal. The browser never decides a tax amount.
"""
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

STATES = {
    '01': 'Jammu and Kashmir', '02': 'Himachal Pradesh', '03': 'Punjab', '04': 'Chandigarh',
    '05': 'Uttarakhand', '06': 'Haryana', '07': 'Delhi', '08': 'Rajasthan', '09': 'Uttar Pradesh',
    '10': 'Bihar', '11': 'Sikkim', '12': 'Arunachal Pradesh', '13': 'Nagaland', '14': 'Manipur',
    '15': 'Mizoram', '16': 'Tripura', '17': 'Meghalaya', '18': 'Assam', '19': 'West Bengal',
    '20': 'Jharkhand', '21': 'Odisha', '22': 'Chhattisgarh', '23': 'Madhya Pradesh', '24': 'Gujarat',
    '26': 'Dadra and Nagar Haveli and Daman and Diu', '27': 'Maharashtra', '29': 'Karnataka',
    '30': 'Goa', '31': 'Lakshadweep', '32': 'Kerala', '33': 'Tamil Nadu', '34': 'Puducherry',
    '35': 'Andaman and Nicobar Islands', '36': 'Telangana', '37': 'Andhra Pradesh', '38': 'Ladakh',
    '97': 'Other Territory',
}
# Union territories without a legislature charge UTGST where a state charges SGST.
UTGST_STATES = {'04', '26', '31', '35', '38', '97'}

RATES = ['0', '0.1', '0.25', '1', '1.5', '3', '5', '6', '7.5', '12', '18', '28', '40']
MAIN_RATES = ['0', '5', '18', '40']
OLD_RATES = {Decimal('12'), Decimal('28')}
OLD_RATES_UNTIL = '2025-09-21'

UQC = {
    'NOS': 'Numbers', 'PCS': 'Pieces', 'KGS': 'Kilograms', 'GMS': 'Grams', 'MTS': 'Metric tonnes',
    'QTL': 'Quintals', 'LTR': 'Litres', 'MLT': 'Millilitres', 'KLR': 'Kilolitres', 'MTR': 'Metres',
    'CMS': 'Centimetres', 'KME': 'Kilometres', 'SQF': 'Square feet', 'SQM': 'Square metres',
    'SQY': 'Square yards', 'CBM': 'Cubic metres', 'CCM': 'Cubic centimetres', 'BOX': 'Boxes',
    'BAG': 'Bags', 'BTL': 'Bottles', 'CAN': 'Cans', 'CTN': 'Cartons', 'DOZ': 'Dozens',
    'PAC': 'Packs', 'PRS': 'Pairs', 'ROL': 'Rolls', 'SET': 'Sets', 'TBS': 'Tablets',
    'TUB': 'Tubes', 'UNT': 'Units', 'YDS': 'Yards', 'OTH': 'Others',
}

DOC_TYPES = {
    'invoice': {'label': 'Tax invoice', 'prefix': 'INV'},
    'bill_of_supply': {'label': 'Bill of supply', 'prefix': 'BOS'},
    'credit_note': {'label': 'Credit note', 'prefix': 'CN'},
    'debit_note': {'label': 'Debit note', 'prefix': 'DN'},
    'delivery_challan': {'label': 'Delivery challan', 'prefix': 'DC'},
    'quotation': {'label': 'Quotation', 'prefix': 'QTN'},
    'proforma': {'label': 'Proforma invoice', 'prefix': 'PI'},
}
RECEIVABLE = ('invoice', 'bill_of_supply', 'debit_note')
CHALLAN = 'delivery_challan'
NON_SUPPLY = ('quotation', 'proforma', CHALLAN)
NOTES = ('credit_note', 'debit_note')

SUPPLY_TYPES = {
    'domestic': 'Regular (within India)',
    'sez_pay': 'SEZ, with payment of IGST',
    'sez_lut': 'SEZ, under LUT without IGST',
    'export_pay': 'Export, with payment of IGST',
    'export_lut': 'Export, under LUT without IGST',
}
REGISTRATIONS = {
    'regular': 'Regular GST', 'composition': 'Composition scheme', 'unregistered': 'Not registered',
}
CUSTOMER_TYPES = {
    'registered': 'Registered business', 'unregistered': 'Consumer or unregistered business',
    'sez': 'SEZ unit or developer', 'overseas': 'Overseas customer',
}
TAXABILITY = {'taxable': 'Taxable', 'nil': 'Nil-rated', 'exempt': 'Exempt', 'nongst': 'Non-GST'}
TURNOVER = {'upto5': 'Up to ₹5 crore', '5to10': '₹5 crore to ₹10 crore', 'above10': '₹10 crore or more'}
# When goods may move on a challan instead of an invoice (CGST Rules, rule 55).
# True: the goods are being supplied, so tax is shown and an invoice follows.
CHALLAN_REASONS = {
    'Supply, invoice to follow': True, 'Goods on approval': True, 'Supply of liquid gas': True,
    'Job work': False, 'Return after job work': False, 'Repair or replacement': False,
    'Exhibition or demo': False, 'Transfer between own premises': False, 'Others': False,
}
NOTE_REASONS = ['Sales return', 'Post-sale discount', 'Deficiency in service',
                'Correction in invoice', 'Change in place of supply', 'Others']

CENT = Decimal('0.01')
ALPHABET = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
NUMBER_RE = re.compile(r'[A-Za-z0-9/-]{1,16}')


def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


# ---------- GSTIN ----------

def gstin_check_digit(first14):
    total = 0
    for i, ch in enumerate(first14):
        product = ALPHABET.index(ch) * (2 if i % 2 else 1)
        total += product // 36 + product % 36
    return ALPHABET[(36 - total % 36) % 36]


def gstin_error(gstin, supplier=False):
    """None when valid, otherwise what is wrong with it."""
    gstin = gstin or ''
    if len(gstin) != 15:
        return 'A GSTIN has 15 characters.'
    if not re.fullmatch(r'\d{2}[0-9A-Z]{13}', gstin):
        return 'A GSTIN starts with a 2-digit state code, followed by capital letters and digits.'
    if gstin[:2] not in STATES:
        return f'{gstin[:2]} is not a GST state code.'
    if supplier and not re.fullmatch(r'\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]', gstin):
        return 'This GSTIN does not contain a valid PAN.'
    if gstin_check_digit(gstin[:14]) != gstin[14]:
        return 'The last character does not match the rest of the GSTIN. Check for a typing mistake.'
    return None


# ---------- dates ----------

def financial_year(iso):
    d = date.fromisoformat(iso)
    start = d.year if d.month >= 4 else d.year - 1
    return f'{start % 100:02d}-{(start + 1) % 100:02d}'


def note_deadline(original_iso):
    """Section 34(2): 30 November after the end of the original supply's financial year."""
    d = date.fromisoformat(original_iso)
    return date(d.year + 1 if d.month >= 4 else d.year, 11, 30).isoformat()


# ---------- calculation ----------

def is_inter_state(seller_state, pos, supply_type):
    return supply_type != 'domestic' or (bool(seller_state) and bool(pos) and seller_state != pos)


def charges_tax(registration, doc_type, supply_type):
    return (registration == 'regular' and doc_type != 'bill_of_supply'
            and not supply_type.endswith('_lut'))


def _line_discount(line, gross):
    value = Decimal(str(line.get('discount') or 0))
    return money(gross * value / 100) if line.get('discountType', 'pct') == 'pct' else money(value)


def _share_invoice_discount(doc):
    """Split a discount on the whole invoice over its items, in proportion to their amounts.

    A discount shown on the invoice reduces the taxable value (CGST Act, section 15(3)(a)),
    so with several GST rates each item must carry its own part of it.
    """
    nets = []
    for line in doc.get('lines', []):
        gross = money(Decimal(str(line['qty'])) * Decimal(str(line['rate'])))
        nets.append(gross - _line_discount(line, gross))
    total, value = sum(nets, Decimal(0)), Decimal(str(doc.get('invoiceDiscount') or 0))
    if not value or total <= 0:
        return [Decimal(0)] * len(nets), Decimal(0)
    amount = money(total * value / 100) if doc.get('invoiceDiscountType', 'pct') == 'pct' else money(value)
    shares = [money(amount * n / total) for n in nets]
    shares[nets.index(max(nets))] += amount - sum(shares)  # paise left over from rounding
    return shares, amount


def calculate(doc, seller):
    """Tax for a document. Returns {'lines', 'totals', 'interState', 'ut', 'taxTable'}."""
    supply_type = doc.get('supplyType', 'domestic')
    pos = doc.get('placeOfSupply', '')
    inter = is_inter_state(seller.get('stateCode', ''), pos, supply_type)
    taxed = charges_tax(seller.get('registration', 'regular'), doc.get('docType', 'invoice'), supply_type)
    if doc.get('docType') == CHALLAN:  # rule 55(1)(vii): tax only when the goods are being supplied
        taxed = taxed and CHALLAN_REASONS.get(doc.get('challanReason'), False)
    inclusive = bool(doc.get('taxInclusive')) and taxed
    reverse = bool(doc.get('reverseCharge'))
    keys = ('gross', 'discount', 'taxable', 'cgst', 'sgst', 'igst', 'cess')
    sums = {k: Decimal(0) for k in keys}
    lines, table = [], {}
    shares, invoice_discount = _share_invoice_discount(doc)

    for raw, share in zip(doc.get('lines', []), shares):
        qty, rate = Decimal(str(raw['qty'])), Decimal(str(raw['rate']))
        gross = money(qty * rate)
        disc = _line_discount(raw, gross) + share
        net = gross - disc
        apply_tax = taxed and raw.get('taxability', 'taxable') == 'taxable'
        gst = Decimal(str(raw.get('gstRate') or 0)) if apply_tax else Decimal(0)
        cess_rate = Decimal(str(raw.get('cessRate') or 0)) if apply_tax else Decimal(0)
        taxable = money(net * 100 / (100 + gst + cess_rate)) if inclusive else net
        cgst = sgst = igst = Decimal(0)
        if inter:
            igst = money(taxable * gst / 100)
        else:
            cgst = sgst = money(taxable * gst / 200)
        cess = money(taxable * cess_rate / 100)
        tax = cgst + sgst + igst + cess
        part = dict(gross=gross, discount=disc, taxable=taxable, cgst=cgst, sgst=sgst, igst=igst, cess=cess)
        for k in keys:
            sums[k] += part[k]
        # The discount the person typed stays in 'discount'; its rupee value is 'discountAmt'.
        lines.append({**raw, **{'discountAmt' if k == 'discount' else k: float(v) for k, v in part.items()},
                      'appliedGst': float(gst), 'appliedCess': float(cess_rate),
                      'total': float(taxable + (0 if reverse else tax))})
        row = table.setdefault((raw.get('hsn', ''), gst), {k: Decimal(0) for k in keys})
        for k in keys:
            row[k] += part[k]

    tax_total = sums['cgst'] + sums['sgst'] + sums['igst'] + sums['cess']
    before = sums['taxable'] + (0 if reverse else tax_total)
    grand = before.quantize(Decimal('1'), rounding=ROUND_HALF_UP) if doc.get('roundOff', True) else before
    totals = {k: float(v) for k, v in sums.items()}
    totals.update(invoiceDiscount=float(invoice_discount), tax=float(tax_total), roundOff=float(money(grand - before)), grand=float(money(grand)))
    return {
        'lines': lines, 'totals': totals, 'interState': inter,
        'ut': pos in UTGST_STATES and not inter,
        'taxTable': [{'hsn': h, 'rate': float(r), **{k: float(v) for k, v in row.items()}}
                     for (h, r), row in table.items()],
    }


# ---------- wording ----------

def title(doc, seller):
    kind = doc.get('docType', 'invoice')
    if kind == 'invoice':
        if seller.get('registration') == 'unregistered':
            return 'Invoice'
        kinds = {l.get('taxability', 'taxable') == 'taxable' for l in doc.get('lines', [])}
        if kinds == {True, False} and not doc.get('buyer', {}).get('gstin'):
            return 'Invoice-cum-bill of supply'  # rule 46A
    return DOC_TYPES[kind]['label']


def declarations(doc, seller):
    """Statements the rules require on the face of the document."""
    result = []
    kind, supply = doc.get('docType'), doc.get('supplyType', 'domestic')
    if seller.get('registration') == 'composition' and kind not in NON_SUPPLY:
        result.append('Composition taxable person, not eligible to collect tax on supplies')
    if kind == CHALLAN:
        return ['Goods sent on a delivery challan. This is not a tax invoice.']
    if supply in ('export_pay', 'sez_pay'):
        result.append('SUPPLY MEANT FOR EXPORT/SUPPLY TO SEZ UNIT OR SEZ DEVELOPER FOR AUTHORISED '
                      'OPERATIONS ON PAYMENT OF INTEGRATED TAX')
    if supply in ('export_lut', 'sez_lut'):
        result.append('SUPPLY MEANT FOR EXPORT/SUPPLY TO SEZ UNIT OR SEZ DEVELOPER FOR AUTHORISED '
                      'OPERATIONS UNDER BOND OR LETTER OF UNDERTAKING WITHOUT PAYMENT OF INTEGRATED TAX')
        if seller.get('lut'):
            result.append(f"LUT ARN: {seller['lut']}")
    if kind in NON_SUPPLY:
        result.append('This is not a tax invoice.')
    return result


# ---------- checks ----------

def check(doc, seller, calc, today):
    """What stops a document from being issued (errors) and what deserves a second look (warnings)."""
    errors, warnings = [], []
    err = lambda field, msg: errors.append({'field': field, 'message': msg})
    warn = lambda msg: warnings.append(msg)

    kind, supply = doc['docType'], doc['supplyType']
    buyer, billing = doc.get('buyer', {}), doc.get('buyer', {}).get('billing', {})
    registration = seller.get('registration', 'regular')
    regular = registration == 'regular'
    big = seller.get('turnover', 'upto5') != 'upto5'
    b2b = bool(buyer.get('gstin'))
    is_supply = kind not in NON_SUPPLY
    challan = kind == CHALLAN
    totals = calc['totals']

    # Supplier
    if not seller.get('legalName') or not seller.get('address') or not seller.get('stateCode'):
        err('business', 'Add your business name, address and state in Settings first.')
    if registration != 'unregistered':
        problem = gstin_error(seller.get('gstin'), supplier=True)
        if problem:
            err('business', f'Your GSTIN in Settings needs fixing. {problem}')

    # Buyer
    if not buyer.get('name'):
        err('buyer', 'Choose or enter a customer.')
    if b2b:
        problem = gstin_error(buyer['gstin'])
        if problem:
            err('buyer', f"Customer GSTIN: {problem}")
        if billing.get('stateCode') and billing['stateCode'] != buyer['gstin'][:2] and buyer['gstin'][:2] in STATES:
            warn(f"The customer’s GSTIN is for {STATES[buyer['gstin'][:2]]}, but their address is in "
                 f"{STATES[billing['stateCode']]}. Check which one is right.")
        if buyer['gstin'] == seller.get('gstin') and is_supply:
            warn('The customer has the same GSTIN as your business.')
    if buyer.get('type') in ('registered', 'sez') and not b2b:
        err('buyer', 'A registered customer needs a GSTIN.')
    if supply.startswith('sez') and buyer.get('type') != 'sez':
        err('supplyType', 'SEZ supply needs a customer marked as an SEZ unit or developer.')
    if supply.startswith('export') and buyer.get('type') != 'overseas':
        err('supplyType', 'Export needs a customer marked as overseas.')
    if supply == 'domestic' and buyer.get('type') in ('sez', 'overseas'):
        err('supplyType', 'Choose the SEZ or export supply type for this customer.')
    if supply.startswith('export'):
        if not billing.get('country') or billing['country'].lower() == 'india':
            err('buyer', 'An export invoice needs the destination country.')
        if not billing.get('line'):
            err('buyer', 'An export invoice needs the customer’s address.')
    elif doc.get('placeOfSupply') not in STATES:
        err('placeOfSupply', 'Choose the place of supply.')
    if b2b and not billing.get('line') and is_supply:
        err('buyer', 'A registered customer’s address is required on the invoice.')
    if not b2b and supply == 'domestic' and is_supply and totals['taxable'] >= 50000 \
            and not (billing.get('line') and billing.get('stateCode')):
        err('buyer', 'For ₹50,000 or more to an unregistered customer, add their address and state.')
    if supply.endswith('_lut') and not seller.get('lut') and is_supply:
        err('supplyType', 'Add your LUT reference (ARN) in Settings to supply without IGST.')
    if supply != 'domestic' and not regular:
        err('supplyType', 'Export and SEZ supply types here are for regular GST registration.')

    if challan:
        if not doc.get('challanReason'):
            err('challanReason', 'Choose why the goods are being sent.')
        if not billing.get('line') and not (buyer.get('shipping') or {}).get('line'):
            err('buyer', 'A delivery challan needs the customer’s address.')
        if totals['taxable'] <= 0 and doc['lines']:
            err('lines', 'Enter the value of the goods. A challan needs it even when nothing is being sold.')
        if doc['lines'] and all(l['kind'] == 'service' for l in doc['lines']):
            warn('A challan is for goods. Check that these items are goods and not services.')

    # Type of document
    if kind == 'bill_of_supply' and regular and \
            any(l['taxability'] == 'taxable' and l['gstRate'] > 0 for l in doc['lines']):
        err('docType', 'A bill of supply is only for exempt or nil-rated items. Use a tax invoice.')
    if kind == 'invoice' and registration == 'composition':
        err('docType', 'Under the composition scheme, issue a bill of supply instead of a tax invoice.')
    if kind == 'invoice' and regular and doc['lines'] and \
            all(l['taxability'] != 'taxable' for l in doc['lines']):
        err('docType', 'Every item is exempt or nil-rated, so issue a bill of supply.')
    if registration == 'composition' and calc['interState'] and is_supply and \
            any(l['kind'] == 'goods' for l in doc['lines']):
        warn('Composition dealers generally cannot sell goods to another state.')
    if doc.get('reverseCharge') and doc.get('taxInclusive'):
        err('reverseCharge', 'With reverse charge, enter prices without tax.')
    if doc.get('reverseCharge') and not b2b:
        warn('Reverse charge normally applies only when the customer is registered.')

    # Lines
    if not doc['lines']:
        err('lines', 'Add at least one item.')
    if doc.get('invoiceDiscount') and totals.get('discount', 0) > totals.get('gross', 0):
        err('invoiceDiscount', 'The discounts add up to more than the invoice.')
    for i, line in enumerate(doc['lines'], 1):
        if not line['description']:
            err('lines', f'Item {i}: add a description.')
        if line['qty'] <= 0:
            err('lines', f'Item {i}: quantity must be more than zero.')
        if calc['lines'][i - 1]['taxable'] < 0:
            err('lines', f'Item {i}: the discount is larger than the amount.')
        hsn, code = line['hsn'], 'SAC' if line['kind'] == 'service' else 'HSN'
        if registration != 'unregistered' and (is_supply or challan):
            need = 6 if big else 4
            if not hsn and (challan or big or b2b or supply != 'domestic'):
                err('lines', f'Item {i}: add the {code} code.')
            elif hsn and (challan or big or b2b or supply != 'domestic') and len(hsn) < need:
                err('lines', f'Item {i}: the {code} code needs at least {need} digits.')
        if hsn and not re.fullmatch(r'\d{4}|\d{6}|\d{8}', hsn):
            err('lines', f'Item {i}: an {code} code has 4, 6 or 8 digits.')
        if hsn and line['kind'] == 'service' and not hsn.startswith('99'):
            err('lines', f'Item {i}: SAC codes for services start with 99.')
        if Decimal(str(line['gstRate'])) in OLD_RATES and doc['docDate'] > OLD_RATES_UNTIL \
                and line['taxability'] == 'taxable' and regular:
            warn(f"Item {i}: most goods and services left the {line['gstRate']:g}% rate on "
                 '22 September 2025. Confirm this item still uses it.')
    if totals['grand'] <= 0 and doc['lines'] and is_supply:
        err('lines', 'The total must be more than zero.')

    # Credit and debit notes
    if kind in NOTES:
        original = doc.get('original') or {}
        if not original.get('number') or not original.get('date'):
            err('original', 'Enter the number and date of the original invoice.')
        elif original['date'] > doc['docDate']:
            err('original', 'The note cannot be dated before the original invoice.')
        elif kind == 'credit_note' and doc['docDate'] > note_deadline(original['date']):
            warn(f"The last date to reduce GST with this credit note was {note_deadline(original['date'])}. "
                 'Ask your accountant about a commercial credit note.')
        if not doc.get('reason'):
            err('reason', 'Choose the reason for this note.')

    # Dates and follow-up compliance
    if doc['docDate'] > today:
        warn('The document date is in the future.')
    if doc.get('dueDate') and doc['dueDate'] < doc['docDate']:
        err('dueDate', 'The due date is before the document date.')
    needs_irn = regular and big and kind in ('invoice',) + NOTES and (b2b or supply.startswith('export'))
    if needs_irn and not (doc.get('irn') or {}).get('irn'):
        extra = ' within 30 days of the invoice date' if seller.get('turnover') == 'above10' else ''
        warn('At your turnover this document normally needs an e-invoice. Register it on the '
             f'Invoice Registration Portal{extra}, then add the IRN here.')
    goods = any(l['kind'] == 'goods' for l in doc['lines'])
    if challan and calc['interState'] and doc.get('challanReason') == 'Job work' and not doc.get('ewayBillNo'):
        warn('Goods sent to another state for job work need an e-way bill whatever their value.')
    elif goods and kind in ('invoice', 'bill_of_supply', CHALLAN) and totals['grand'] > 50000 \
            and not doc.get('ewayBillNo') and not doc.get('challans'):
        warn('Moving goods worth more than ₹50,000 usually needs an e-way bill. '
             'Some states set a higher limit for movement within the state.')
    return errors, warnings


# ---------- amount in words ----------

_ONES = ('Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen '
         'Fifteen Sixteen Seventeen Eighteen Nineteen').split()
_TENS = '_ _ Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety'.split()


def _words(n):
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + (f' {_ONES[n % 10]}' if n % 10 else '')
    for size, name in ((10 ** 7, 'Crore'), (10 ** 5, 'Lakh'), (1000, 'Thousand'), (100, 'Hundred')):
        if n >= size:
            head, rest = divmod(n, size)
            return f'{_words(head)} {name}' + (f' {_words(rest)}' if rest else '')


def amount_in_words(value):
    value = money(str(value))
    if value < 0:  # only an unfinished draft whose discount is too large
        return 'Minus ' + amount_in_words(-value)
    rupees, paise = int(value), int((value % 1) * 100)
    result = f"Rupees {_words(rupees)}"
    if paise:
        result += f' and {_words(paise)} Paise'
    return result + ' Only'
