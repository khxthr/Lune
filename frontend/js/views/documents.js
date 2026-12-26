import { del, download, get, post, put } from '../api.js';
import { $, $$, STATES, area, badge, busy, confirmDialog, day, dialog, field, html, inr, options, price, owed, qty, render, select, toast } from '../ui.js';
import { rowLinks } from './dashboard.js';

const LISTS = {
  invoices: { title: 'Invoices', due: true, types: ['invoice', 'bill_of_supply'], states: ['open', 'overdue', 'partial', 'paid', 'draft', 'cancelled'], make: [['invoice', 'New invoice']], empty: 'Issue an invoice and it will be listed here with what is still due.' },
  quotations: { title: 'Quotations', types: ['quotation', 'proforma'], states: ['draft', 'issued', 'invoiced', 'cancelled'], make: [['proforma', 'New proforma'], ['quotation', 'New quotation']], empty: 'Send a price first, then turn the accepted quotation into an invoice.' },
  challans: { title: 'Delivery challans', types: ['delivery_challan'], states: ['to_invoice', 'invoiced', 'issued', 'draft', 'cancelled'], make: [['delivery_challan', 'New delivery challan']], empty: 'Send goods with a challan first, then turn it into an invoice.' },
  notes: { title: 'Credit and debit notes', due: true, types: ['credit_note', 'debit_note'], states: ['draft', 'issued', 'unpaid', 'cancelled'], make: [], empty: 'To correct an issued invoice, open it and choose Credit note or Debit note.' },
};

export async function documents(el, { name, query, app }) {
  const L = LISTS[name], regular = app.business.registration === 'regular';
  const make = name === 'invoices' && regular ? [['bill_of_supply', 'New bill of supply'], ...L.make] : L.make;
  const f = { q: '', type: '', state: query.get('state') || '', from: '', to: '', customer: query.get('customer') || '', page: 1 };
  render(el, html`<div class="head"><h1>${L.title}</h1>${make.map(([t, l], i) => html`<a class="btn ${i === make.length - 1 ? 'primary' : ''}" href="#/new/${t}">${l}</a>`)}</div><section class="panel">
    <div class="filters"><input type="search" name="q" placeholder="Number, customer or GSTIN" aria-label="Search">
      <select name="type" aria-label="Document type"><option value="">All types</option>${L.types.map((t) => html`<option value="${t}">${app.config.docTypes[t]}</option>`)}</select>
      <select name="state" aria-label="Status"><option value="">Any status</option>${L.states.map((s) => html`<option value="${s}" ${s === f.state ? html`selected` : ''}>${s === 'open' ? 'All unpaid' : STATES[s]}</option>`)}</select>
      <input type="date" name="from" aria-label="From date"><input type="date" name="to" aria-label="To date"></div>${f.customer ? html`<p style="margin-bottom:12px">Showing one customer. <a href="#/${name}">Show all</a></p>` : ''}<div id="list"></div></section>`);
  let seq = 0, timer;
  const load = async () => {
    const mine = ++seq;
    const r = await get(`/bills?${new URLSearchParams({ ...f, group: L.types.join(',') })}`);
    if (mine !== seq || !el.isConnected) return;
    const filtered = f.q || f.type || f.state || f.from || f.to || f.customer;
    render($('#list', el), r.count ? html`<div class="scroll"><table class="list"><thead><tr><th>Number</th><th>Customer</th><th class="opt">Date</th>${L.due ? html`<th class="opt">Due</th>` : ''}<th class="num opt2">Total</th>${L.due ? html`<th class="num">Outstanding</th>` : ''}${!L.due ? html`<th>Invoice</th>` : ''}<th>Status</th></tr></thead><tbody>
      ${r.bills.map((b) => html`<tr data-go="#/doc/${b.id}"><td class="nw"><a href="#/doc/${b.id}">${b.number || 'Draft'}</a>${b.docType !== L.types[0] ? html`<div class="muted small">${app.config.docTypes[b.docType]}</div>` : ''}</td><td>${b.customer || 'No customer'}</td><td class="nw opt">${day(b.docDate)}</td>${L.due ? html`<td class="nw opt">${day(b.dueDate)}</td>` : ''}<td class="num opt2">${inr(b.grand)}</td>${L.due ? html`<td class="num"><strong>${owed(b)}</strong></td>` : ''}${!L.due ? html`<td class="nw">${b.invoice ? html`<a href="#/doc/${b.invoice.id}">${b.invoice.number}</a>` : ''}</td>` : ''}<td>${badge(b.state)}</td></tr>`)}</tbody></table></div>
      <div class="pager"><span>${r.count} ${r.count === 1 ? 'document' : 'documents'}, ${inr(r.total)} issued${r.due ? `, ${inr(r.due)} outstanding` : ''}</span>${r.pages > 1 ? html`<span><button class="btn small" data-p="${r.page - 1}" ${r.page < 2 ? html`disabled` : ''}>Previous</button> Page ${r.page} of ${r.pages} <button class="btn small" data-p="${r.page + 1}" ${r.page >= r.pages ? html`disabled` : ''}>Next</button></span>` : ''}</div>`
      : html`<div class="empty"><h2>${filtered ? 'Nothing matches these filters' : `No ${L.title.toLowerCase()} yet`}</h2><p>${filtered ? 'Change or clear a filter to see more.' : L.empty}</p></div>`);
    rowLinks(el);
    $$('[data-p]', el).forEach((b) => { b.onclick = () => { f.page = Number(b.dataset.p); load(); }; });
  };
  $('.filters', el).addEventListener('input', (e) => { f[e.target.name] = e.target.value; f.page = 1; clearTimeout(timer); timer = setTimeout(load, 200); });
  await load();
}

/* ---------- one document ---------- */

function qrImage(text, big) {
  try { const q = window.qrcode(0, big ? 'L' : 'M'); q.addData(text); q.make(); return html`<div class="qr"><img alt="QR code" src="${q.createDataURL(4, 0)}"></div>`; } catch { return ''; }
}
const upi = (d) => {
  const s = d.seller;
  if (!s.upi || !(d.balance > 0) || d.supplyType.startsWith('export')) return '';
  return `upi://pay?pa=${encodeURIComponent(s.upi).replace('%40', '@')}&pn=${encodeURIComponent(s.tradeName || s.legalName)}&am=${d.balance.toFixed(2)}&cu=INR&tn=${encodeURIComponent(d.number)}`;
};

function sheet(d, cfg) {
  const s = d.seller, b = d.buyer, t = d.totals, ut = d.ut ? 'UTGST' : 'SGST';
  const challan = d.docType === 'delivery_challan', valueWord = challan ? 'Taxable value' : 'Amount';
  const taxed = t.tax > 0 || d.lines.some((l) => l.appliedGst), disc = t.discount > 0, note = ['credit_note', 'debit_note'].includes(d.docType), offer = ['quotation', 'proforma', 'delivery_challan'].includes(d.docType);
  const place = (a) => [a.address || a.line, [a.city, [cfg.states[a.stateCode], a.pincode].filter(Boolean).join(' '), a.country && a.country !== 'India' ? a.country : ''].filter(Boolean).join(', ')].filter(Boolean).map((x) => html`<div>${x}</div>`);
  const pos = d.placeOfSupply === '96' ? 'Outside India (96)' : d.placeOfSupply ? `${cfg.states[d.placeOfSupply]} (${d.placeOfSupply})` : '';
  const facts = [['Number', d.number || 'Given on issue'], ['Date', day(d.docDate)], ['Due date', day(d.dueDate)], ['Place of supply', pos], ['Reverse charge', offer || d.legacy || s.registration === 'unregistered' ? '' : d.reverseCharge ? 'Yes' : 'No'],
    ['Original invoice', note ? `${d.original.number}, ${day(d.original.date)}` : ''], ['Reason', d.reason], ['Customer order no.', d.poNumber], ['Reason for sending', d.challanReason], ['Invoice', d.invoice?.number], ['Quotation', d.source?.number], ['Delivery challan', [...(d.challans || []).map((c) => `${c.number}, ${day(c.date)}`), d.dcNo].filter(Boolean).join('\n')], ['Payment terms', d.paymentTerms], ['E-way bill', d.ewayBillNo], ['Vehicle', d.vehicleNo], ['Transporter', d.transporter]].filter(([, v]) => v);
  const money = [...(disc && !d.taxInclusive ? [['Before discount', t.gross], ['Discount', -t.discount]] : []), [taxed ? 'Taxable value' : valueWord, t.taxable], ...(taxed ? (d.interState ? [['IGST', t.igst]] : [['CGST', t.cgst], [ut, t.sgst]]) : []), ...(t.cess ? [['Cess', t.cess]] : []), ...(d.reverseCharge && taxed ? [['Tax payable by customer', -t.tax]] : []), ...(t.roundOff ? [['Round off', t.roundOff]] : [])];
  const bank = [['Bank', s.bankName], ['Account name', s.accountName], ['Account no.', s.accountNumber], ['IFSC', s.ifsc], ['UPI', s.upi]].filter(([, v]) => v);
  const link = upi(d);
  return html`<article class="sheet"><div class="row"><div>${s.logo ? html`<img class="logo" src="${s.logo}" alt="">` : ''}<div class="name">${s.legalName || 'Your business name'}</div>${s.tradeName && s.tradeName !== s.legalName ? html`<div>${s.tradeName}</div>` : ''}<div class="k">${s.tagline}</div>${place(s)}${s.gstin ? html`<div>GSTIN <b>${s.gstin}</b></div>` : ''}<div class="k">${[s.phone, s.email].filter(Boolean).join('  ')}</div></div>
    <div><h2>${d.title}</h2>${d.status === 'cancelled' ? html`<div class="stamp">Cancelled</div>` : ''}${d.status === 'draft' ? html`<div style="text-align:right">${badge('draft')}</div>` : ''}</div></div>
    <div class="meta">${facts.map(([k, v]) => html`<div><span class="k">${k}</span><b>${v}</b></div>`)}</div>
    <div class="parties"><div><div class="k">${challan ? 'Consignee' : 'Bill to'}</div><strong>${b.name || 'No customer'}</strong>${b.contact ? html`<div>${b.contact}</div>` : ''}${place(b.billing)}${b.billing.stateCode ? html`<div class="k">State code ${b.billing.stateCode}</div>` : ''}${b.gstin ? html`<div>GSTIN <b>${b.gstin}</b></div>` : ''}<div class="k">${[b.phone, b.email].filter(Boolean).join('  ')}</div></div>
      ${b.shipping ? html`<div><div class="k">Deliver to</div>${place(b.shipping)}<div class="k">State code ${b.shipping.stateCode}</div></div>` : ''}</div>
    <table><thead><tr><th>#</th><th>Item</th><th>HSN/SAC</th><th class="num">Qty</th><th class="num">Rate</th>${disc ? html`<th class="num">Discount</th>` : ''}<th class="num">${taxed ? 'Taxable value' : valueWord}</th>${taxed ? html`<th class="num">GST</th><th class="num">Total</th>` : ''}</tr></thead><tbody>
    ${d.lines.map((l, i) => html`<tr><td class="k">${i + 1}</td><td><b>${l.description}</b>${l.details ? html`<div class="k">${l.details}</div>` : ''}${l.taxability !== 'taxable' ? html`<div class="k">${cfg.taxability[l.taxability]}</div>` : ''}</td><td>${l.hsn}</td><td class="num">${qty(l.qty)} ${l.unit}</td><td class="num">${price(l.rate)}</td>${disc ? html`<td class="num">${inr(l.discountAmt, false)}</td>` : ''}<td class="num">${inr(l.taxable, false)}</td>${taxed ? html`<td class="num">${inr(l.cgst + l.sgst + l.igst + l.cess, false)}<div class="k">${l.appliedGst}%${l.appliedCess ? ` + ${l.appliedCess}% cess` : ''}</div></td><td class="num">${inr(l.total, false)}</td>` : ''}</tr>`)}</tbody></table>
    <div class="after"><div><div class="k">Amount in words</div><b>${d.words}</b>${taxed && d.taxTable?.length ? html`<table class="tt"><thead><tr><th>HSN/SAC</th><th class="num">Taxable</th>${d.interState ? html`<th class="num">IGST</th>` : html`<th class="num">CGST</th><th class="num">${ut}</th>`}${t.cess ? html`<th class="num">Cess</th>` : ''}</tr></thead><tbody>${d.taxTable.map((r) => html`<tr><td>${r.hsn || 'None'}</td><td class="num">${inr(r.taxable, false)}</td>${d.interState ? html`<td class="num">${inr(r.igst, false)} (${r.rate}%)</td>` : html`<td class="num">${inr(r.cgst, false)} (${r.rate / 2}%)</td><td class="num">${inr(r.sgst, false)} (${r.rate / 2}%)</td>`}${t.cess ? html`<td class="num">${inr(r.cess, false)}</td>` : ''}</tr>`)}</tbody></table>` : ''}</div>
      <div class="money">${money.map(([k, v]) => html`<div><span>${k}</span><span>${inr(v, false)}</span></div>`)}<div class="grand"><span>Total</span><span>${inr(t.grand)}</span></div>${d.paid ? html`<div><span>Received</span><span>${inr(-d.paid, false)}</span></div>` : ''}${d.credited ? html`<div><span>Credited</span><span>${inr(-d.credited, false)}</span></div>` : ''}${(d.paid || d.credited) && d.status === 'issued' ? html`<div><b>Balance due</b><b>${inr(d.balance)}</b></div>` : ''}</div></div>
    ${d.declarations.map((x) => html`<p class="decl">${x}</p>`)}${d.reverseCharge ? html`<p class="decl">Tax on this supply is payable by the recipient under reverse charge.</p>` : ''}
    ${d.irn?.irn ? html`<div class="row block"><div style="min-width:0;overflow-wrap:anywhere"><b>E-invoice</b><div class="k">IRN ${d.irn.irn}</div><div class="k">${d.irn.ackNo ? `Ack no. ${d.irn.ackNo}` : ''} ${day(d.irn.ackDate)}</div></div>${d.irn.qr ? qrImage(d.irn.qr, true) : ''}</div>` : ''}
    ${d.notes ? html`<div class="block"><span class="k">Notes</span><br>${d.notes}</div>` : ''}${d.terms ? html`<div class="block"><span class="k">Terms</span><br>${d.terms}</div>` : ''}
    <div class="foot"><div>${challan ? html`<div class="k">Received in good condition</div><div class="k" style="margin-top:74px">Receiver’s signature, name and date</div>` : bank.length && d.docType !== 'credit_note' ? html`<div class="k">Pay to</div>${bank.map(([k, v]) => html`<div>${k} <b>${v}</b></div>`)}` : ''}</div><div>${link ? html`${qrImage(link)}<div class="k">Scan to pay by UPI</div>` : ''}</div>
      <div class="sign">${d.legacy ? html`<span class="k">Computer-generated bill</span>` : html`<span>For ${s.legalName || 'your business'}</span><span><b>${s.signatory}</b><br><span class="k">Authorised signatory</span></span>`}</div></div></article>`;
}

export async function documentView(el, { args, app }) {
  const cfg = app.config;
  let d = await get(`/bills/${args[0]}`);
  const reload = (x) => { d = x; draw(); };
  const go = async (to) => { location.hash = `#/edit/${(await post(`/bills/${d.id}/copy`, to ? { to } : {})).id}`; };

  // On a narrow screen the page is shrunk to fit, like a PDF, so no amount is hidden at the side.
  const fit = () => { const page = $('.sheet', el); if (page) page.style.zoom = Math.min(1, $('.sheet-scroll', el).clientWidth / 700); };
  function draw() {
    const issued = d.status === 'issued', draft = d.status === 'draft', receivable = ['invoice', 'bill_of_supply', 'debit_note'].includes(d.docType), offer = ['quotation', 'proforma'].includes(d.docType), challan = d.docType === 'delivery_challan';
    render(el, html`<div class="head"><h1>${d.number || `Draft ${cfg.docTypes[d.docType].toLowerCase()}`}</h1>${badge(d.state)}
      ${draft && !d.legacy ? html`<a class="btn primary" href="#/edit/${d.id}">Edit draft</a>` : ''}
      ${issued && offer ? html`<button class="btn ${d.invoice ? '' : 'primary'}" data-do="invoice">${d.invoice ? 'Convert again' : 'Convert to invoice'}</button>` : ''}
      ${d.state === 'to_invoice' || (challan && d.state === 'issued') ? html`<button class="btn primary" data-do="invoice">Create invoice</button>` : ''}
      ${issued && d.balance > 0 ? html`<button class="btn primary" data-do="pay">Record payment</button>` : ''}
      <button class="btn" data-do="pdf">Download PDF</button><button class="btn" data-do="print">Print</button></div>
      ${d.legacy ? html`<div class="notice">This bill was made in the earlier version of Lune, so it is shown as it was saved. ${draft ? 'Copy it to a new draft to finish it.' : ''}</div>` : ''}
      ${d.status === 'cancelled' ? html`<div class="notice bad"><strong>Cancelled</strong>${d.cancelReason}</div>` : ''}
      ${d.warnings?.length ? html`<div class="notice"><strong>Please check</strong><ul>${d.warnings.map((w) => html`<li>${w}</li>`)}</ul></div>` : ''}
      <div class="docview"><div class="sheet-scroll">${sheet(d, cfg)}</div><aside>
        ${d.invoice ? html`<section class="panel"><h2>Invoice</h2><a href="#/doc/${d.invoice.id}">${d.invoice.number}</a></section>` : ''}
        ${d.challans?.length ? html`<section class="panel"><h2>Delivery challans</h2><ul class="stack">${d.challans.map((c) => html`<li><a href="#/doc/${c.id}">${c.number}</a> <span class="muted small">${day(c.date)}</span></li>`)}</ul></section>` : ''}
        ${issued && receivable ? html`<section class="panel"><h2>Payments</h2><dl class="facts"><div><dt>Total</dt><dd>${inr(d.totals.grand)}</dd></div>${d.credited ? html`<div><dt>Credited</dt><dd>${inr(d.credited)}</dd></div>` : ''}<div><dt>Received</dt><dd>${inr(d.paid)}</dd></div><div><dt>Outstanding</dt><dd>${inr(d.balance)}</dd></div></dl>
          ${d.payments.length ? html`<ul class="pay" style="border-top:1px solid var(--line);margin-top:12px">${d.payments.map((p) => html`<li><span><b>${inr(p.amount)}</b><br><span class="muted small">${p.mode}, ${day(p.date)}${p.reference ? html`<br>${p.reference}` : ''}</span></span><button class="link small" data-unpay="${p.id}">Remove</button></li>`)}</ul>` : ''}</section>` : ''}
        <section class="panel"><h2>Actions</h2><div class="stack">
          ${issued ? html`<button class="btn" data-do="copies">PDF with all copies</button>` : ''}
          ${issued && cfg.emailEnabled ? html`<button class="btn" data-do="email">Email to customer</button>` : ''}
          ${issued && receivable ? html`<button class="btn" data-do="credit_note">Credit note</button><button class="btn" data-do="debit_note">Debit note</button>` : ''}
          ${issued && !offer && !d.legacy ? html`<button class="btn" data-do="compliance">${challan ? 'E-way bill and vehicle' : 'E-invoice and e-way bill'}</button>` : ''}
          <button class="btn" data-do="copy">Copy to a new draft</button>
          ${issued && !d.invoice ? html`<button class="btn danger" data-do="cancel">Cancel document</button>` : ''}${draft ? html`<button class="btn danger" data-do="delete">Delete draft</button>` : ''}</div></section></aside></div>`);
    fit();
  }
  const actions = {
    pdf: () => download(`/bills/${d.id}/pdf`), copies: () => download(`/bills/${d.id}/pdf?copies=all`), print: () => window.print(),
    copy: () => go(),
    async invoice() { if (!d.invoice || await confirmDialog('Already invoiced', `This was billed on ${d.invoice.number}. Create another invoice only if you are billing it in parts.`, 'Create another')) await go('invoice'); }, credit_note: () => go('credit_note'), debit_note: () => go('debit_note'),
    async pay() {
      const modes = ['UPI', 'Bank transfer', 'Cash', 'Cheque', 'Card', 'TDS deducted', 'Other'];
      const r = await dialog('Record payment', html`<div class="grid">${field('Amount (₹)', 'amount', d.balance.toFixed(2), { type: 'number', step: '0.01', min: '0.01', max: d.balance.toFixed(2), required: true, hint: `${inr(d.balance)} is due` })}${field('Date received', 'date', cfg.today, { type: 'date', required: true })}${select('Paid by', 'mode', options(Object.fromEntries(modes.map((m) => [m, m]))))}${field('Reference', 'reference', '', { placeholder: 'UTR or cheque number' })}</div>`, 'Record payment', (v) => post(`/bills/${d.id}/payments`, v));
      if (r) { reload(r); toast('Payment recorded'); }
    },
    async compliance() {
      const i = d.irn || {}, road = html`${field('E-way bill number', 'ewayBillNo', d.ewayBillNo)}${field('Vehicle number', 'vehicleNo', d.vehicleNo)}${field('Transporter', 'transporter', d.transporter)}`;
      const r = d.docType === 'delivery_challan' ? await dialog('E-way bill and vehicle', html`<div class="grid">${road}</div>`, 'Save details', (v) => put(`/bills/${d.id}/compliance`, v)) : await dialog('E-invoice and e-way bill', html`<p class="muted" style="margin-bottom:16px">Register the document on the government portals, then copy the details here. Lune prints them on the invoice.</p><div class="grid">${field('IRN', 'irn', i.irn, { wide: true, maxlength: 64 })}${field('Acknowledgement no.', 'ackNo', i.ackNo)}${field('Acknowledgement date', 'ackDate', i.ackDate, { type: 'date' })}${area('Signed QR code text', 'qr', i.qr, { hint: 'The long text in the portal’s response, not a picture.' })}${field('E-way bill number', 'ewayBillNo', d.ewayBillNo)}${field('Vehicle number', 'vehicleNo', d.vehicleNo)}${field('Transporter', 'transporter', d.transporter)}</div>`, 'Save details', (v) => put(`/bills/${d.id}/compliance`, v));
      if (r) { reload(r); toast('Details saved'); }
    },
    async email() {
      const from = d.seller.tradeName || d.seller.legalName;
      const r = await dialog('Email to customer', html`<div class="grid">${field('To', 'to', d.buyer.email, { type: 'email', required: true, wide: true })}${field('Subject', 'subject', `${d.title} ${d.number} from ${from}`, { wide: true })}${area('Message', 'message', `Hello${d.buyer.contact ? ` ${d.buyer.contact}` : ''},\n\nPlease find ${d.title.toLowerCase()} ${d.number} for ${inr(d.totals.grand)} attached.${d.balance > 0 && d.dueDate ? ` The payment is due by ${day(d.dueDate)}.` : ''}\n\nThank you,\n${from}`)}</div><p class="muted small" style="margin-top:10px">The PDF is attached.</p>`, 'Send email', (v) => post(`/bills/${d.id}/email`, v));
      if (r) toast(r.message);
    },
    async cancel() {
      const r = await dialog(`Cancel ${d.number}?`, html`<p style="margin-bottom:14px">The number stays on record and is not used again. This cannot be undone. If the invoice is already in a filed GST return, issue a credit note instead.</p>${field('Reason', 'reason', '', { required: true })}`, 'Cancel document', (v) => post(`/bills/${d.id}/cancel`, v));
      if (r) { reload(r); toast('Document cancelled'); }
    },
    async delete() { if (await confirmDialog('Delete this draft?', 'It will be removed permanently.', 'Delete draft')) { await del(`/bills/${d.id}`); toast('Draft deleted'); location.hash = `#/${Object.keys(LISTS).find((k) => LISTS[k].types.includes(d.docType))}`; } },
  };
  el.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-do], [data-unpay]'); if (!b) return;
    if (b.dataset.unpay) { if (await confirmDialog('Remove this payment?', 'The balance due will go up by this amount.', 'Remove payment')) await busy(b, async () => reload(await del(`/bills/${d.id}/payments/${b.dataset.unpay}`))); return; }
    await busy(b, actions[b.dataset.do]);
  });
  window.addEventListener('resize', fit);
  app.leave = () => window.removeEventListener('resize', fit);
  draw();
}
