import { get } from '../api.js';
import { $, $$, badge, day, html, inr, owed, render, short } from '../ui.js';

const DRAFTS = { invoices: 'Invoices', quotations: 'Quotations', challans: 'Challans', notes: 'Notes' };
const AGE = ['#a9cdbd', '#f0c36a', '#dc8f2a', '#b75a1b', '#8c2416'];

function chart(all) {
  // A narrow screen has room for the latest six months. The table below always lists all twelve.
  const small = window.innerWidth < 640, months = small ? all.slice(-6) : all;
  const W = small ? 380 : 720, H = 230, L = 62, B = 26, T = 10, plot = H - B - T;
  const top = Math.max(...months.flatMap((m) => [m.sales, m.received]), 1);
  const mag = 10 ** Math.floor(Math.log10(top / 3)), step = [1, 2, 2.5, 5, 10].map((s) => s * mag).find((s) => s * 3 >= top);
  const max = step * 3, y = (v) => T + plot - Math.max(0, v) / max * plot, slot = (W - L) / months.length, w = 14;
  const bar = (x, v, c) => { const h = T + plot - y(v), r = Math.min(4, h); return h < 0.5 ? '' : html`<path fill="${c}" d="M${x} ${T + plot}v${-(h - r)}q0 ${-r} ${r} ${-r}h${w - 2 * r}q${r} 0 ${r} ${r}v${h - r}z"/>`; };
  const name = (m, long) => new Date(`${m}-01T00:00:00`).toLocaleDateString('en-IN', long ? { month: 'long', year: 'numeric' } : { month: 'short' });
  return html`<div class="chart-scroll"><div class="chart"><svg viewBox="0 0 ${W} ${H}" role="group" aria-label="Sales and payments received in the last ${months.length} months">
    ${[0, 1, 2, 3].map((i) => html`<line x1="${L}" x2="${W}" y1="${y(step * i)}" y2="${y(step * i)}" stroke="#d5deda" stroke-width="1"/><text x="${L - 8}" y="${y(step * i) + 4}" text-anchor="end">${short(step * i)}</text>`)}
    ${months.map((m, i) => { const x = L + slot * i, c = x + slot / 2; return html`${bar(c - w - 1, m.sales, '#0b7a55')}${bar(c + 1, m.received, '#d98a00')}
      <text x="${c}" y="${H - 6}" text-anchor="middle">${name(m.month)}</text>
      <rect class="hit" role="img" tabindex="0" x="${x}" y="${T}" width="${slot}" height="${plot}" data-x="${c / W}" data-t="${name(m.month, true)}" data-s="${inr(m.sales)}" data-r="${inr(m.received)}" aria-label="${name(m.month, true)}: sales ${inr(m.sales)}, received ${inr(m.received)}"/>`; })}
    </svg><div class="tip" hidden></div></div></div>
    <details style="margin-top:14px"><summary class="small">Show as a table</summary><div class="scroll"><table class="list"><thead><tr><th>Month</th><th class="num">Sales</th><th class="num">Received</th></tr></thead><tbody>${all.map((m) => html`<tr><td>${name(m.month, true)}</td><td class="num">${inr(m.sales)}</td><td class="num">${inr(m.received)}</td></tr>`)}</tbody></table></div></details>`;
}

export async function dashboard(el, { app }) {
  const d = await get('/reports/dashboard');
  const { business } = app;
  const setup = !business.complete;
  if (!d.any) {
    render(el, html`<div class="head"><h1>Home</h1></div><section class="panel empty"><h2>${setup ? 'Start with your business details' : 'Create your first invoice'}</h2>
      <p>${setup ? 'Your name, address, state and GSTIN go on every invoice, and decide which tax applies.' : 'Your sales, payments and GST for the month will show here.'}</p>
      <a class="btn primary" href="${setup ? '#/settings' : '#/new/invoice'}">${setup ? 'Add business details' : 'New invoice'}</a></section>`);
    return;
  }
  const draftLinks = Object.entries(d.drafts).filter(([, n]) => n);
  const late = d.ageing.filter((a) => a.amount > 0);
  const month = new Date(`${app.config.today}T00:00:00`).toLocaleDateString('en-IN', { month: 'long' });
  render(el, html`<div class="head"><h1>Home</h1></div>
    ${setup ? html`<div class="notice"><strong>Your business details are incomplete</strong><a href="#/settings">Add them in Settings</a> before you issue an invoice.</div>` : ''}
    <div class="dash">
      <section class="panel"><div class="panel-head"><h2>To collect</h2><a href="#/invoices?state=open">See unpaid invoices</a></div>
        <p class="big">${inr(d.outstanding)}</p>
        <p class="muted">${d.openCount} unpaid ${d.openCount === 1 ? 'invoice' : 'invoices'}${d.overdueCount ? html`, <strong style="color:var(--red)">${inr(d.overdue)} overdue</strong>` : ', none overdue'}</p>
        ${late.length ? html`<div class="age" aria-hidden="true">${d.ageing.map((a, i) => a.amount > 0 ? html`<i style="flex:${a.amount / d.outstanding};background:${AGE[i]}"></i>` : '')}</div>
        <ul class="keys">${d.ageing.map((a, i) => a.amount > 0 ? html`<li><i style="background:${AGE[i]}"></i>${a.label} <b>${inr(a.amount)}</b></li>` : '')}</ul>` : ''}</section>
      <section class="panel"><h2>${month}</h2><dl class="facts">
        <div><dt>Sales, including GST</dt><dd>${inr(d.sales)}</dd></div><div><dt>Received</dt><dd>${inr(d.received)}</dd></div>
        <div><dt>GST on sales</dt><dd>${inr(d.taxTotal)}</dd></div>${d.toInvoice ? html`<div><dt>Challans to invoice</dt><dd><a href="#/challans?state=to_invoice">${d.toInvoice}</a></dd></div>` : ''}<div><dt>Drafts to finish</dt><dd>${draftLinks.length ? draftLinks.map(([k, n], i) => html`${i ? ', ' : ''}<a href="#/${k}?state=draft">${n} in ${DRAFTS[k]}</a>`) : 'None'}</dd></div></dl></section>
      <section class="panel full"><div class="panel-head"><h2>Sales and payments, last ${window.innerWidth < 640 ? 6 : 12} months</h2><ul class="keys"><li><i style="background:#0b7a55"></i>Sales</li><li><i style="background:#d98a00"></i>Received</li></ul></div>${chart(d.months)}</section>
      <section class="panel full"><div class="panel-head"><h2>Latest documents</h2><a href="#/invoices">All invoices</a></div>
        <div class="scroll"><table class="list"><thead><tr><th>Number</th><th>Customer</th><th class="opt">Date</th><th class="num opt">Total</th><th class="num">Outstanding</th><th>Status</th></tr></thead><tbody>
        ${d.recent.map((r) => html`<tr data-go="#/doc/${r.id}"><td class="nw"><a href="#/doc/${r.id}">${r.number || 'Draft'}</a><div class="muted small">${app.config.docTypes[r.docType]}</div></td><td>${r.customer || 'No customer'}</td><td class="nw opt">${day(r.docDate)}</td><td class="num opt">${inr(r.grand)}</td><td class="num">${owed(r)}</td><td>${badge(r.state)}</td></tr>`)}
        </tbody></table></div></section></div>`);
  rowLinks(el);
  const tip = $('.tip', el);
  $$('.hit', el).forEach((h) => {
    const show = () => { render(tip, html`<b>${h.dataset.t}</b>Sales ${h.dataset.s}<br>Received ${h.dataset.r}`); tip.style.left = `${Math.min(88, Math.max(14, h.dataset.x * 100))}%`; tip.style.top = '40%'; tip.hidden = false; };
    h.addEventListener('pointerenter', show); h.addEventListener('focus', show);
    h.addEventListener('pointerleave', () => { tip.hidden = true; }); h.addEventListener('blur', () => { tip.hidden = true; });
  });
}

export function rowLinks(el) {
  $$('tr[data-go]', el).forEach((r) => r.addEventListener('click', (e) => { if (!e.target.closest('a, button')) location.hash = r.dataset.go; }));
}
