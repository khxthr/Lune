// html`` escapes every value unless it was itself made by html``.
class Safe { constructor(s) { this.s = s; } toString() { return this.s; } }
const esc = (v) => String(v).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const put = (v) => (v === null || v === undefined || v === false || v === true) ? '' : Array.isArray(v) ? v.map(put).join('') : v instanceof Safe ? v.s : esc(v);
export const html = (parts, ...values) => new Safe(parts.reduce((out, p, i) => out + p + (i < values.length ? put(values[i]) : ''), ''));
export const render = (el, content) => { el.innerHTML = put(content); return el; };

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const fmt = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const inr = (v, symbol = true) => `${v < 0 ? '−' : ''}${symbol ? '₹' : ''}${fmt.format(Math.abs(v || 0))}`;
export const price = (v) => new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 4 }).format(v || 0);
export const short = (v) => {
  const a = Math.abs(v), f = (n) => n.toFixed(n < 10 ? 1 : 0).replace(/\.0$/, '');
  return `${v < 0 ? '−' : ''}₹${a >= 1e7 ? `${f(a / 1e7)} cr` : a >= 1e5 ? `${f(a / 1e5)} lakh` : a >= 1e3 ? `${f(a / 1e3)}k` : Math.round(a)}`;
};
export const day = (iso) => {
  const d = new Date(`${iso}T00:00:00`);
  return iso && !Number.isNaN(+d) ? d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }) : iso || '';
};
export const addDays = (iso, n) => { const d = new Date(`${iso}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + Number(n)); return d.toISOString().slice(0, 10); };
export const qty = (v) => String(Number(Number(v).toFixed(3)));

export function toast(message, bad = false) {
  const el = document.createElement('div');
  el.className = `toast${bad ? ' bad' : ''}`;
  el.textContent = message;
  $('#toasts').append(el);
  setTimeout(() => el.remove(), bad ? 7000 : 3500);
}

export const STATES = { draft: 'Draft', issued: 'Issued', unpaid: 'Unpaid', partial: 'Part paid', paid: 'Paid', overdue: 'Overdue', cancelled: 'Cancelled', issuing: 'Issuing', to_invoice: 'To invoice', invoiced: 'Invoiced' };
/** Outstanding amount for a table cell. Blank where nothing can be owed, such as drafts and credit notes. */
export const owed = (d) => (['unpaid', 'partial', 'overdue', 'paid'].includes(d.state) ? inr(d.balance) : '');
export const badge = (s) => html`<span class="badge ${s}">${STATES[s] || s}</span>`;
export const options = (map, selected) => Object.entries(map).map(([k, v]) => html`<option value="${k}" ${k === String(selected ?? '') ? new Safe('selected') : ''}>${v}</option>`);
export const states = (map, selected, blank = 'Choose a state') => [html`<option value="">${blank}</option>`, ...Object.entries(map).sort((a, b) => a[1].localeCompare(b[1])).map(([k, v]) => html`<option value="${k}" ${k === selected ? new Safe('selected') : ''}>${v} (${k})</option>`)];
export const attr = (on, name) => (on ? new Safe(name) : '');

/** <label> with an input. `o` may hold type, hint, required, wide and any extra attributes. */
export function field(label, name, value = '', o = {}) {
  const { hint, wide, type = 'text', required, control, ...rest } = o;
  const extra = new Safe(Object.entries(rest).map(([k, v]) => `${k}="${esc(v)}"`).join(' '));
  return html`<label class="field ${wide ? 'wide' : ''}"><span>${label}${required ? '' : o.optional === 'show' ? ' (optional)' : ''}</span>${control
    || html`<input name="${name}" type="${type}" value="${value ?? ''}" ${attr(required, 'required')} ${extra}>`}${hint ? html`<small>${hint}</small>` : ''}</label>`;
}
export const select = (label, name, opts, o = {}) => field(label, name, '', { ...o, control: html`<select name="${name}">${opts}</select>` });
export const area = (label, name, value, o = {}) => field(label, name, '', { wide: true, ...o, control: html`<textarea name="${name}" rows="3">${value || ''}</textarea>` });

export const values = (form) => Object.fromEntries($$('[name]', form).filter((e) => e.type !== 'radio' || e.checked).map((e) => [e.name, e.type === 'checkbox' ? e.checked : e.value]));

/** Runs an async action from a button, blocks double clicks, and shows any error. */
export async function busy(button, work) {
  if (button?.disabled) return undefined;
  if (button) button.disabled = true;
  try { return await work(); } catch (e) { if (e.status !== 401) toast(e.message, true); return undefined; } finally { if (button) button.disabled = false; }
}

/** Dialog with a form. Resolves with onSave's result, or null when closed. */
export function dialog(title, content, saveLabel, onSave, setup) {
  return new Promise((resolve) => {
    const d = document.createElement('dialog');
    d.setAttribute('aria-label', title);
    render(d, html`<form><header><h2>${title}</h2><button type="button" class="x" aria-label="Close">×</button></header>
      <div class="body">${content}</div><p class="form-error" role="alert"></p>
      <footer><button type="button" class="btn cancel">Close</button><button class="btn primary">${saveLabel}</button></footer></form>`);
    document.body.append(d);
    let result = null;
    d.addEventListener('close', () => { d.remove(); resolve(result); });
    $('.x', d).onclick = $('.cancel', d).onclick = () => d.close();
    $('form', d).onsubmit = async (e) => {
      e.preventDefault();
      const b = $('.primary', d);
      if (b.disabled) return;
      b.disabled = true;
      try { result = await onSave(values(d), d); d.close(); } catch (err) { $('.form-error', d).textContent = err.message; } finally { b.disabled = false; }
    };
    setup?.(d);
    d.showModal();
  });
}
export const confirmDialog = (title, text, label) => dialog(title, html`<p>${text}</p>`, label, async () => true);
