import { get, post, put, rescue, session } from '../api.js';
import { $, $$, addDays, area, badge, busy, day, field, html, inr, options, qty, render, select, states, toast, values } from '../ui.js';
import { customerDialog, itemDialog, readTax, taxOptions } from './masters.js';

const BLANK = () => ({ description: '', details: '', hsn: '', kind: 'goods', qty: 1, unit: 'NOS', rate: '', discount: '', discountType: 'pct', gstRate: 18, taxability: 'taxable', cessRate: '' });

export async function editor(el, { name, args, app }) {
  const cfg = app.config, biz = app.business;
  const [doc, cust, itm] = await Promise.all([
    name === 'edit' ? get(`/bills/${args[0]}`) : { docType: args[0] in cfg.docTypes ? args[0] : 'invoice', docDate: cfg.today, supplyType: 'domestic', placeOfSupply: biz.stateCode || '', roundOff: true, buyer: {}, lines: [BLANK()], terms: biz.terms, notes: biz.notes, original: {} },
    get('/customers'), get('/items')]);
  const kept = rescue.read(), restored = kept?.email === app.email && kept.hash === location.hash;
  if (restored) Object.assign(doc, kept.data);
  if (name === 'edit' && (doc.status !== 'draft' || doc.legacy)) { location.hash = `#/doc/${doc.id}`; return; }
  let id = doc.id, customers = cust.customers, items = itm.items, buyer = doc.buyer, customerId = doc.customerId || '', dirty = false, timer, seq = 0;
  if (biz.registration === 'composition' && doc.docType === 'invoice') doc.docType = 'bill_of_supply';
  const receivable = ['invoice', 'bill_of_supply', 'debit_note'].includes(doc.docType);
  if (!doc.dueDate && receivable) doc.dueDate = addDays(doc.docDate, biz.dueDays ?? 30);
  const note = ['credit_note', 'debit_note'].includes(doc.docType), label = cfg.docTypes[doc.docType];
  const regular = biz.registration === 'regular';
  const challan = doc.docType === 'delivery_challan', bills = ['invoice', 'bill_of_supply'].includes(doc.docType);
  let chosen = (doc.challans || []).map((c) => c.id), open = [];
  const offerWord = note ? 'note' : doc.docType === 'quotation' ? 'quotation' : 'invoice';

  const lineRow = (l) => html`<div class="line">
    <div class="desc" data-l="Item"><input data-f="description" list="item-names" value="${l.description}" placeholder="Item name" aria-label="Item name"></div>
    <div data-l="Quantity"><input data-f="qty" type="number" step="any" min="0" value="${l.qty === '' ? '' : qty(l.qty)}" aria-label="Quantity"></div>
    <div class="rate" data-l="Rate"><input data-f="rate" type="number" step="any" min="0" value="${l.rate}" placeholder="0.00" aria-label="Rate"></div>
    <div class="disc" data-l="Discount"><span class="pair"><input data-f="discount" type="number" step="any" min="0" value="${l.discount || ''}" placeholder="0" aria-label="Discount"><select data-f="discountType" aria-label="Discount in percent or rupees">${options({ pct: '%', amt: '₹' }, l.discountType || 'pct')}</select></span></div>
    <div class="tax" data-l="GST"><select data-f="tax" aria-label="GST">${taxOptions(cfg, l)}</select></div>
    <div class="amount" aria-label="Amount">0.00</div><button type="button" class="x" aria-label="Remove item">×</button>
    <div class="more"><select data-f="kind" aria-label="Goods or service">${options({ goods: 'Goods', service: 'Service' }, l.kind)}</select>
      <input data-f="hsn" inputmode="numeric" maxlength="8" value="${l.hsn}" placeholder="${l.kind === 'service' ? 'SAC code' : 'HSN code'}" aria-label="HSN or SAC code">
      <select data-f="unit" aria-label="Unit">${Object.entries(cfg.units).map(([k, v]) => html`<option value="${k}" title="${v}" ${k === l.unit ? html`selected` : ''}>${k}</option>`)}</select>
      <input data-f="details" value="${l.details}" placeholder="Details (optional)" aria-label="Details">
      <input data-f="cessRate" type="number" step="any" min="0" value="${l.cessRate || ''}" placeholder="Cess %" aria-label="Cess percent"></div><input type="hidden" data-f="challanId" value="${l.challanId || ''}"></div>`;

  render(el, html`<div class="head"><h1>${id ? 'Edit' : 'New'} ${label.toLowerCase()}</h1>${id ? badge('draft') : ''}</div>
    ${biz.complete ? '' : html`<div class="notice"><strong>Add your business details first</strong>Your state and GSTIN decide the tax. <a href="#/settings">Open Settings</a></div>`}
    <form class="editor" novalidate autocomplete="off"><div>
      <section class="panel"><h2>Customer</h2><div class="filters"><select id="customer" style="flex:1 1 240px" aria-label="Customer"></select><button type="button" class="btn" id="new-customer">New customer</button></div><div id="buyer"></div></section>
      <section class="panel"><h2>Details</h2><div class="grid">
        ${field('Date', 'docDate', doc.docDate, { type: 'date', required: true })}${receivable ? field('Due date', 'dueDate', doc.dueDate, { type: 'date' }) : ''}
        ${regular ? select('Supply type', 'supplyType', options(cfg.supplyTypes, doc.supplyType)) : ''}
        ${select('Place of supply', 'placeOfSupply', states(cfg.states, doc.placeOfSupply))}
        ${note ? html`${field('Original invoice number', 'o_number', doc.original?.number, { required: true })}${field('Original invoice date', 'o_date', doc.original?.date, { type: 'date', required: true })}
          ${select('Reason', 'reason', options({ '': 'Choose a reason', ...Object.fromEntries(cfg.reasons.map((r) => [r, r])) }, doc.reason))}` : ''}
        ${challan ? select('Reason for sending', 'challanReason', options({ '': 'Choose a reason', ...Object.fromEntries(cfg.challanReasons.map((r) => [r, r])) }, doc.challanReason || 'Supply, invoice to follow')) : ''}
        ${field('Customer order no.', 'poNumber', doc.poNumber)}${field('Payment terms', 'paymentTerms', doc.paymentTerms, { placeholder: 'For example, 30 days' })}</div></section>
      ${bills ? html`<section class="panel" id="challan-box" hidden></section>` : ''}
      <section class="panel"><h2>Items</h2><div class="lines"><div class="line labels"><span>Item</span><span>Quantity</span><span>Rate</span><span>Discount</span><span>GST</span><span class="num">${regular ? 'Taxable' : 'Amount'}</span><span></span></div><div id="lines">${doc.lines.map(lineRow)}</div></div>
        <div class="filters" style="margin:14px 0 0"><button type="button" class="btn" id="add-line">Add item</button><button type="button" class="btn" id="new-item">Save a new item to your list</button></div>
        <datalist id="item-names"></datalist></section>
      <section class="panel"><details ${doc.dcNo || doc.vehicleNo || doc.transporter || doc.ewayBillNo ? html`open` : ''}><summary>Delivery and transport</summary><div class="grid">${challan ? '' : field('Other challan no.', 'dcNo', doc.dcNo, { hint: 'Only for a challan made outside Lune.' })}${field('Transporter', 'transporter', doc.transporter)}${field('Vehicle number', 'vehicleNo', doc.vehicleNo)}${field('E-way bill number', 'ewayBillNo', doc.ewayBillNo)}</div></details></section>
      <section class="panel"><div class="grid">${area('Notes for the customer', 'notes', doc.notes)}${area('Terms', 'terms', doc.terms)}</div></section></div>
      <aside><section class="panel"><h2>Summary</h2>${challan ? '' : html`<label class="field" style="margin-bottom:12px"><span>Discount on the whole ${offerWord}</span><span class="pair"><input name="invoiceDiscount" type="number" step="any" min="0" value="${doc.invoiceDiscount || ''}" placeholder="0"><select name="invoiceDiscountType" aria-label="Discount in percent or rupees">${options({ pct: '%', amt: '₹' }, doc.invoiceDiscountType || 'pct')}</select></span></label>`}<dl class="sum" id="sum"></dl><div class="stack" style="margin-top:16px">
        ${regular && !challan ? html`<label class="check"><input type="checkbox" name="taxInclusive" ${doc.taxInclusive ? html`checked` : ''}>Rates include GST</label><label class="check"><input type="checkbox" name="reverseCharge" ${doc.reverseCharge ? html`checked` : ''}>Reverse charge: customer pays the tax</label>` : ''}
        <label class="check"><input type="checkbox" name="roundOff" ${doc.roundOff !== false ? html`checked` : ''}>Round to the nearest rupee</label></div></section>
        <div id="checks"></div><div class="stack"><button type="button" class="btn primary" id="issue">Issue ${label.toLowerCase()}</button><button type="button" class="btn" id="save">Save draft</button></div>
        <p class="muted small" style="margin-top:10px">An issued document gets its number and can no longer be edited.</p></aside></form>`);

  const form = $('form', el);
  const readLine = (row) => { const v = Object.fromEntries($$('[data-f]', row).map((i) => [i.dataset.f, i.value])); const { tax, ...rest } = v; return { ...rest, qty: v.qty || 0, rate: v.rate || 0, ...readTax(tax) }; };
  const collect = () => {
    const v = values(form);
    return { ...v, docType: doc.docType, customerId, buyer, source: doc.source, challans: chosen.map((c) => ({ id: c })), lines: $$('#lines .line', el).map(readLine).filter((l) => l.description || Number(l.rate)),
      original: note ? { id: v.o_number === doc.original?.number ? doc.original?.id : '', number: v.o_number, date: v.o_date } : {} };
  };
  const fillCustomers = () => render($('#customer', el), html`<option value="">${buyer.name && !customerId ? buyer.name : 'Choose a customer'}</option>${customers.map((c) => html`<option value="${c.id}" ${c.id === customerId ? html`selected` : ''}>${c.name}${c.gstin ? ` (${c.gstin})` : ''}</option>`)}`);
  const fillItems = () => render($('#item-names', el), items.map((i) => html`<option value="${i.name}">${i.hsn} ${inr(i.rate)}</option>`));
  const showBuyer = () => {
    const b = buyer.billing || {};
    render($('#buyer', el), buyer.name ? html`<div class="party"><strong>${buyer.name}</strong><br>${[b.line, b.city, cfg.states[b.stateCode], b.pincode, b.country !== 'India' ? b.country : ''].filter(Boolean).join(', ') || 'No address saved'}<br>${buyer.gstin ? `GSTIN ${buyer.gstin}` : cfg.customerTypes[buyer.type]}${customerId ? html` <button type="button" class="link" id="edit-customer" style="margin-left:10px">Edit</button>` : ''}</div>` : '');
  };
  let billed = customerId;
  const pick = (c) => {
    customerId = c?.id || ''; buyer = c ? { ...c } : {};
    if (c) {
      const supply = form.supplyType;
      if (supply) supply.value = c.type === 'overseas' ? (biz.lut ? 'export_lut' : 'export_pay') : c.type === 'sez' ? (biz.lut ? 'sez_lut' : 'sez_pay') : 'domestic';
      form.placeOfSupply.value = c.shipping?.stateCode || c.billing.stateCode || biz.stateCode || '';
    }
    showBuyer(); syncSupply(); changed();
    if (customerId !== billed) { billed = customerId; loadChallans(true); }
  };
  const showChallans = () => {
    const box = $('#challan-box', el); if (!box) return;
    box.hidden = !open.length;
    render(box, html`<h2>Delivery challans to bill</h2><p class="muted small" style="margin-bottom:10px">Tick a challan to add its items. Its number is printed on the invoice.</p><ul class="challans">${open.map((c) => html`<li><label class="check"><input type="checkbox" data-challan="${c.id}" ${chosen.includes(c.id) ? html`checked` : ''}><span><b>${c.number}</b>, ${day(c.date)}, ${inr(c.grand)}<br><span class="muted small">${c.lines.map((l) => `${l.description} (${qty(l.qty)} ${l.unit})`).join(', ')}</span></span></label></li>`)}</ul>`);
  };
  const loadChallans = async (fresh) => {
    if (!bills) return;
    const mine = customerId;
    if (fresh) { // another customer: their challans do not belong here
      chosen = []; $$('#lines .line', el).filter((r) => $('[data-f=challanId]', r).value).forEach((r) => r.remove());
      if (!$('#lines .line', el)) render($('#lines', el), lineRow(BLANK()));
    }
    const found = mine ? (await get(`/bills/open-challans?customer=${mine}`)).challans : [];
    if (mine !== customerId || !el.isConnected) return;
    open = found; showChallans();
  };
  const tick = (box) => {
    const c = open.find((x) => x.id === box.dataset.challan), rows = $$('#lines .line', el);
    if (box.checked) {
      if (form.taxInclusive?.checked) { box.checked = false; toast('Challan rates do not include GST. Untick “Rates include GST” first.', true); return; }
      chosen.push(c.id);
      if (rows.length === 1 && !$('[data-f=description]', rows[0]).value && !Number($('[data-f=rate]', rows[0]).value)) rows[0].remove();
      $('#lines', el).insertAdjacentHTML('beforeend', c.lines.map((l) => lineRow({ ...l, challanId: c.id })).join(''));
    } else {
      chosen = chosen.filter((x) => x !== c.id);
      rows.filter((r) => $('[data-f=challanId]', r).value === c.id).forEach((r) => r.remove());
      if (!$('#lines .line', el)) render($('#lines', el), lineRow(BLANK()));
    }
  };
  const syncSupply = () => { form.placeOfSupply.closest('.field').hidden = (form.supplyType?.value || '').startsWith('export'); };
  const notices = (errors, warnings) => render($('#checks', el), html`${errors.length ? html`<div class="notice bad" role="alert"><strong>Fix before issuing</strong><ul>${errors.map((e) => html`<li>${e.message}</li>`)}</ul></div>` : ''}${warnings.length ? html`<div class="notice"><strong>Please check</strong><ul>${warnings.map((w) => html`<li>${w}</li>`)}</ul></div>` : ''}`);

  async function compute() {
    const mine = ++seq, data = collect();
    try {
      const r = await post('/bills/compute', data);
      if (mine !== seq || !el.isConnected) return;
      const t = r.totals, rows = [[regular ? 'Taxable value' : 'Amount', t.taxable]];
      if (t.discount) rows.unshift(['Before discount', t.gross], ['Discount', -t.discount]);
      if (regular && doc.docType !== 'bill_of_supply' && !(challan && !t.tax)) rows.push(...(r.interState ? [['IGST', t.igst]] : [['CGST', t.cgst], [r.ut ? 'UTGST' : 'SGST', t.sgst]]));
      if (t.cess) rows.push(['Cess', t.cess]);
      if (data.reverseCharge) rows.push(['Paid by customer', -t.tax]);
      if (t.roundOff) rows.push(['Round off', t.roundOff]);
      render($('#sum', el), html`${rows.map(([k, v]) => html`<div><dt>${k}</dt><dd>${inr(v)}</dd></div>`)}<div class="grand"><dt>Total</dt><dd>${inr(t.grand)}</dd></div>`);
      let n = 0;
      $$('#lines .line', el).forEach((row) => { const l = readLine(row); $('.amount', row).textContent = l.description || Number(l.rate) ? inr(r.lines[n++].taxable, false) : '0.00'; });
      // Problems show once there is something to check, so a blank form does not open with errors.
      if (dirty || id) notices(data.lines.length && buyer.name ? r.errors : [], data.lines.length ? r.warnings : []);
    } catch (e) { if (mine === seq && e.status !== 401 && el.isConnected) notices([{ message: e.message }], []); }
  }
  const changed = () => { dirty = true; rescue.save({ email: app.email, hash: location.hash, data: collect() }); clearTimeout(timer); timer = setTimeout(compute, 250); };

  form.addEventListener('input', (e) => {
    if (e.target.dataset.f === 'description') {
      const i = items.find((x) => x.name === e.target.value), row = e.target.closest('.line');
      if (i) { const set = { hsn: i.hsn, kind: i.kind, unit: i.unit, rate: i.rate, details: i.details, cessRate: i.cessRate || '', tax: i.taxability === 'taxable' ? String(i.gstRate) : i.taxability }; for (const [k, v] of Object.entries(set)) $(`[data-f=${k}]`, row).value = v; }
    }
    if (e.target.dataset.f === 'hsn' && e.target.value.startsWith('99')) $('[data-f=kind]', e.target.closest('.line')).value = 'service';
    if (e.target.name === 'docDate' && form.dueDate && e.target.value) form.dueDate.value = addDays(e.target.value, biz.dueDays ?? 30);
    if (e.target.name === 'supplyType') syncSupply();
    if (e.target.dataset.challan) tick(e.target);
    if (e.target.id !== 'customer') changed();
  });
  form.addEventListener('submit', (e) => e.preventDefault());
  $('#customer', el).onchange = (e) => pick(customers.find((c) => c.id === e.target.value));
  const saved = (list, x) => [...list.filter((i) => i.id !== x.id), x].sort((a, b) => a.name.localeCompare(b.name));
  form.addEventListener('click', async (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.id === 'new-customer' || b.id === 'edit-customer') { const c = await customerDialog(cfg, b.id === 'edit-customer' ? customers.find((x) => x.id === customerId) : {}); if (c) { customers = saved(customers, c); customerId = c.id; fillCustomers(); pick(c); } }
    if (b.id === 'add-line') { $('#lines', el).insertAdjacentHTML('beforeend', lineRow(BLANK())); $('#lines .line:last-child input', el).focus(); }
    if (b.id === 'new-item') { const i = await itemDialog(cfg); if (i) { items = saved(items, i); fillItems(); toast('Item saved. Type its name in a row to use it.'); } }
    if (b.classList.contains('x')) { const rows = $$('#lines .line', el); if (rows.length > 1) b.closest('.line').remove(); else render($('#lines', el), lineRow(BLANK())); changed(); }
    if (b.id === 'save' || b.id === 'issue') {
      const other = $(b.id === 'save' ? '#issue' : '#save', el); // busy() switches off the pressed button itself
      other.disabled = true;
      await busy(b, async () => {
        const r = id ? await put(`/bills/${id}`, collect()) : await post('/bills', collect());
        if (!id) { id = r.id; history.replaceState(null, '', `#/edit/${id}`); app.hash = location.hash; }
        dirty = false; rescue.clear();
        if (b.id === 'save') { toast('Draft saved'); return; }
        try {
          const done = await post(`/bills/${id}/issue`, {});
          toast(`${done.number} issued`); location.hash = `#/doc/${id}`;
        } catch (x) {
          if (x.status !== 422) throw x;
          clearTimeout(timer); seq++; notices(x.errors, []); toast('Saved as a draft. Fix the listed details to issue it.', true); $('#checks', el).scrollIntoView({ block: 'center' });
        }
      });
      other.disabled = false;
    }
  });
  const warn = (e) => { if (dirty) e.preventDefault(); };
  window.addEventListener('beforeunload', warn);
  app.dirty = () => dirty;
  app.leave = () => { clearTimeout(timer); if (session.token) rescue.clear(); window.removeEventListener('beforeunload', warn); };
  if (restored) { dirty = true; toast('Your unsaved changes are back'); }
  fillCustomers(); fillItems(); showBuyer(); syncSupply(); await Promise.all([compute(), loadChallans()]);
}
