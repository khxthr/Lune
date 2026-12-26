import { del, get, post, put } from '../api.js';
import { $, $$, area, busy, confirmDialog, dialog, field, html, inr, options, render, select, states, toast } from '../ui.js';

const address = (a, cfg, p, label) => html`${field(label, `${p}line`, a.line, { wide: true, autocomplete: 'off' })}
  ${field('City', `${p}city`, a.city)}${select('State', `${p}state`, states(cfg.states, a.stateCode))}${field('PIN or postal code', `${p}pin`, a.pincode, { inputmode: p ? 'text' : 'numeric' })}`;

export function customerDialog(cfg, c = {}) {
  const b = c.billing || {}, s = c.shipping || {};
  const content = html`<div class="grid">
    ${select('Customer type', 'type', options(cfg.customerTypes, c.type || 'registered'), { wide: true })}
    <div class="gst field wide">${field('GSTIN', 'gstin', c.gstin, { maxlength: 15, autocomplete: 'off', style: 'text-transform:uppercase', hint: 'The state fills in from the first two digits.' })}</div>
    ${field('Business or customer name', 'name', c.name, { required: true, wide: true })}
    ${field('Contact person', 'contact', c.contact)}${field('Phone', 'phone', c.phone, { type: 'tel' })}${field('Email', 'email', c.email, { type: 'email' })}
    ${address(b, cfg, '', 'Billing address')}<div class="land">${field('Country', 'country', b.country || 'India')}</div>
    <label class="check field wide"><input type="checkbox" name="ship" ${c.shipping ? html`checked` : ''}>Deliver to a different address</label></div>
    <div class="grid ship" style="margin-top:16px" ${c.shipping ? '' : html`hidden`}>${address(s, cfg, 's_', 'Delivery address')}</div>`;
  const pack = (v) => ({
    type: v.type, gstin: v.gstin, name: v.name, contact: v.contact, phone: v.phone, email: v.email,
    billing: { line: v.line, city: v.city, stateCode: v.state, pincode: v.pin, country: v.type === 'overseas' ? v.country : 'India' },
    shipping: v.ship ? { line: v.s_line, city: v.s_city, stateCode: v.s_state, pincode: v.s_pin } : null,
  });
  return dialog(c.id ? 'Edit customer' : 'New customer', content, 'Save customer',
    (v) => (c.id ? put(`/customers/${c.id}`, pack(v)) : post('/customers', pack(v))), (d) => {
      const sync = () => {
        const t = $('[name=type]', d).value;
        $('.gst', d).hidden = !['registered', 'sez'].includes(t);
        $('.land', d).hidden = t !== 'overseas'; $('[name=state]', d).closest('.field').hidden = t === 'overseas';
        $('.ship', d).hidden = !$('[name=ship]', d).checked;
      };
      $('[name=type]', d).onchange = $('[name=ship]', d).onchange = sync;
      $('[name=gstin]', d).oninput = (e) => { const code = e.target.value.slice(0, 2); if (cfg.states[code]) $('[name=state]', d).value = code; };
      sync();
    });
}

/** One list for rates and for the kinds of supply that carry no tax. */
export const taxOptions = (cfg, line = {}) => {
  const now = line.taxability && line.taxability !== 'taxable' ? line.taxability : String(line.gstRate ?? 18);
  const opt = (v, l) => html`<option value="${v}" ${v === now ? html`selected` : ''}>${l}</option>`;
  const rest = cfg.rates.filter((r) => !cfg.mainRates.includes(r));
  return html`${cfg.mainRates.map((r) => opt(r, `${r}%`))}<optgroup label="No GST">${Object.entries(cfg.taxability).filter(([k]) => k !== 'taxable').map(([k, v]) => opt(k, v))}</optgroup><optgroup label="Special and older rates">${rest.map((r) => opt(r, `${r}%`))}</optgroup>`;
};
export const readTax = (v) => (Number.isNaN(Number(v)) ? { taxability: v, gstRate: 0 } : { taxability: 'taxable', gstRate: Number(v) });

export function itemDialog(cfg, i = {}) {
  return dialog(i.id ? 'Edit item' : 'New item', html`<div class="grid">
    ${field('Name', 'description', i.name || i.description, { required: true, wide: true })}
    ${select('Type', 'kind', options({ goods: 'Goods', service: 'Service' }, i.kind))}${field('HSN or SAC code', 'hsn', i.hsn, { inputmode: 'numeric', maxlength: 8 })}
    ${select('Unit', 'unit', options(cfg.units, i.unit || 'NOS'))}${field('Rate, before tax (₹)', 'rate', i.rate ?? '', { type: 'number', step: 'any', min: 0, required: true })}
    ${select('GST', 'tax', taxOptions(cfg, i))}${field('Compensation cess %', 'cessRate', i.cessRate || '', { type: 'number', step: 'any', min: 0 })}
    ${area('Description on the invoice', 'details', i.details)}</div>`, 'Save item',
  (v) => { const data = { ...v, ...readTax(v.tax) }; return i.id ? put(`/items/${i.id}`, data) : post('/items', data); });
}

function master({ key, title, one, intro, columns, row, open, hay }) {
  return async (el, { app }) => {
    let all = (await get(`/${key}`))[key];
    const draw = () => {
      const q = ($('[type=search]', el)?.value || '').toLowerCase(), shown = all.filter((x) => hay(x).toLowerCase().includes(q));
      render($('#list', el), all.length ? html`<table class="list"><thead><tr>${columns.map((c) => html`<th class="${{ Rate: 'num', Outstanding: 'num', Contact: 'opt', Place: 'opt', GSTIN: 'opt2', 'HSN/SAC': 'opt2' }[c] || ''}">${c}</th>`)}<th><span class="sr">Actions</span></th></tr></thead><tbody>
        ${shown.map((x) => html`<tr>${row(x, app.config)}<td class="acts"><button class="link" data-edit="${x.id}">Edit</button><button class="link" style="color:var(--red)" data-del="${x.id}">Delete</button></td></tr>`)}</tbody></table>${shown.length ? '' : html`<p class="empty muted">Nothing matches your search.</p>`}`
        : html`<div class="empty"><h2>No ${key} yet</h2><p>${intro}</p><button class="btn primary" data-new>New ${one}</button></div>`);
    };
    render(el, html`<div class="head"><h1>${title}</h1><button class="btn primary" data-new>New ${one}</button></div><section class="panel">
      <div class="filters"><input type="search" placeholder="Search ${key}" aria-label="Search ${key}"></div><div class="scroll" id="list"></div></section>`);
    draw();
    $('[type=search]', el).oninput = draw;
    el.addEventListener('click', async (e) => {
      const t = e.target.closest('button'); if (!t) return;
      const id = t.dataset.edit || t.dataset.del, x = all.find((i) => i.id === id);
      if ('new' in t.dataset || t.dataset.edit) { if (!await open(app.config, x)) return; toast(`${one[0].toUpperCase() + one.slice(1)} saved`); } else if (t.dataset.del) {
        if (!await confirmDialog(`Delete ${x.name}?`, `Invoices that already use this ${one} do not change.`, `Delete ${one}`)) return;
        await busy(t, () => del(`/${key}/${id}`));
      } else return;
      all = (await get(`/${key}`))[key]; draw();
    });
  };
}

export const customers = master({
  key: 'customers', title: 'Customers', one: 'customer', intro: 'Save a customer once and their GSTIN, address and state fill in on every invoice.',
  columns: ['Name', 'GSTIN', 'Place', 'Contact', 'Outstanding'], open: customerDialog, hay: (c) => [c.name, c.gstin, c.contact, c.phone, c.billing.city].join(' '),
  row: (c, cfg) => html`<td><strong>${c.name}</strong><div class="muted small">${cfg.customerTypes[c.type]}</div></td><td class="opt2">${c.gstin || 'None'}</td>
    <td class="opt">${[c.billing.city, cfg.states[c.billing.stateCode] || (c.billing.country !== 'India' ? c.billing.country : '')].filter(Boolean).join(', ')}</td><td class="opt">${c.contact}<div class="muted small">${[c.phone, c.email].filter(Boolean).join(' ')}</div></td><td class="num">${c.outstanding ? html`<a href="#/invoices?state=open&customer=${c.id}">${inr(c.outstanding)}</a>` : inr(0)}</td>`,
});
export const items = master({
  key: 'items', title: 'Items', one: 'item', intro: 'Save the goods and services you sell with their HSN or SAC code, rate and GST.',
  columns: ['Name', 'HSN/SAC', 'GST', 'Rate'], open: itemDialog, hay: (i) => `${i.name} ${i.hsn}`,
  row: (i, cfg) => html`<td><strong>${i.name}</strong><div class="muted small">${i.kind === 'service' ? 'Service' : 'Goods'}</div></td><td class="opt2">${i.hsn || 'None'}</td>
    <td>${i.taxability === 'taxable' ? `${i.gstRate}%${i.cessRate ? ` + ${i.cessRate}% cess` : ''}` : cfg.taxability[i.taxability]}</td><td class="num">${inr(i.rate)} <span class="muted small">per ${i.unit}</span></td>`,
});
