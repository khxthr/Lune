import { download, get } from '../api.js';
import { $, busy, day, html, inr, render } from '../ui.js';

const TAX = [['rate', 'Rate', (v) => `${v}%`], ['taxable', 'Taxable value', 1], ['igst', 'IGST', 1], ['cgst', 'CGST', 1], ['sgst', 'SGST/UTGST', 1], ['cess', 'Cess', 1]];
const DOC = [['number', 'Number'], ['date', 'Date', day], ['name', 'Customer'], ['pos', 'Place of supply']];
const NOTE = [['note', 'Type', (v) => (v === 'C' ? 'Credit' : 'Debit')], ['original', 'Original invoice']];
const SECTIONS = [
  ['b2b', 'Sales to registered customers (B2B)', [...DOC, ['gstin', 'GSTIN'], ['value', 'Invoice value', 1], ...TAX]],
  ['b2cl', 'Large inter-state sales to consumers, above ₹1 lakh (B2CL)', [...DOC, ['value', 'Invoice value', 1], ...TAX]],
  ['b2cs', 'Other sales to consumers (B2CS)', [['pos', 'Place of supply'], ['type', 'Type'], ...TAX]],
  ['exp', 'Exports', [...DOC, ['type', 'Type', (v) => (v === 'WPAY' ? 'With IGST' : 'Under LUT')], ['value', 'Invoice value', 1], ...TAX]],
  ['cdnr', 'Credit and debit notes, registered (CDNR)', [...DOC, ...NOTE, ['value', 'Note value', 1], ...TAX]],
  ['cdnur', 'Credit and debit notes, unregistered (CDNUR)', [...DOC, ...NOTE, ['value', 'Note value', 1], ...TAX]],
  ['hsn', 'HSN and SAC summary', [['segment', 'Segment'], ['hsn', 'Code', (v) => v || 'Missing'], ['unit', 'Unit'], ['qty', 'Quantity', (v) => v], ['value', 'Total value', 1], ...TAX]],
  ['exempt', 'Nil-rated, exempt and non-GST sales', [['supply', 'Supply'], ['nil', 'Nil-rated', 1], ['exempt', 'Exempt', 1], ['nongst', 'Non-GST', 1]]],
  ['documents', 'Documents issued', [['document', 'Document'], ['from', 'First'], ['to', 'Last'], ['total', 'Total', (v) => v], ['cancelled', 'Cancelled', (v) => v], ['net', 'Net', (v) => v]]],
];
const table = (cols, rows) => html`<div class="scroll" tabindex="0" role="region" aria-label="Table, scrolls sideways"><table class="list"><thead><tr>${cols.map(([k, l, f]) => html`<th class="${f && f !== day && typeof rows[0]?.[k] === 'number' ? 'num' : ''}">${l}</th>`)}</tr></thead><tbody>
  ${rows.map((r) => html`<tr>${cols.map(([k, , f]) => html`<td class="${typeof r[k] === 'number' ? 'num' : ['number', 'date', 'original'].includes(k) ? 'nw' : ''}">${f === 1 ? inr(r[k], false) : f ? f(r[k]) : r[k]}</td>`)}</tr>`)}</tbody></table></div>`;

export async function reports(el, { app }) {
  render(el, html`<div class="head"><h1>GST and reports</h1><input type="month" id="period" value="${app.config.today.slice(0, 7)}" max="${app.config.today.slice(0, 7)}" style="width:auto" aria-label="Month"><button class="btn" id="register">Sales register (CSV)</button>
    <p>Figures from the documents you issued in this month. Purchases and input tax credit are not included. Check them with your accountant before filing.</p></div><div id="out"></div>`);
  const load = async () => {
    const p = $('#period', el).value; if (!p) return;
    const r = await get(`/reports/gstr1?period=${p}`);
    if (!el.isConnected || $('#period', el).value !== p) return;
    const has = (k) => (k === 'exempt' ? r.exempt.some((x) => x.nil || x.exempt || x.nongst) : r[k].length);
    render($('#out', el), html`${r.missingHsn ? html`<div class="notice"><strong>${r.missingHsn} ${r.missingHsn === 1 ? 'item has' : 'items have'} no HSN or SAC code</strong>Your accountant may need them for the HSN summary.</div>` : ''}
      ${r.legacy ? html`<div class="notice"><strong>${r.legacy} ${r.legacy === 1 ? 'bill comes' : 'bills come'} from the earlier version of Lune</strong>They have no place of supply, so they are counted as sales within your state. Check them.</div>` : ''}
      <section class="panel"><h2>Outward supplies, as in GSTR-3B</h2>${table([['label', 'Supply'], ...TAX.slice(1)], r.summary)}</section>
      <h2 style="margin:30px 0 14px;font-size:20px">GSTR-1 details</h2>
      ${SECTIONS.some(([k]) => has(k)) ? SECTIONS.filter(([k]) => has(k)).map(([k, title, cols]) => html`<section class="panel"><div class="panel-head"><h2>${title}</h2><button class="btn small" data-csv="${k}">Download CSV</button></div>${table(cols, r[k])}</section>`) : html`<section class="panel empty"><h2>Nothing issued in this month</h2><p>Choose another month, or issue an invoice.</p></section>`}`);
  };
  $('#period', el).onchange = () => busy(null, load);
  el.addEventListener('click', (e) => {
    const b = e.target.closest('button'), p = $('#period', el).value; if (!b) return;
    if (b.id === 'register') busy(b, () => download(`/reports/register.csv?period=${p}`));
    if (b.dataset.csv) busy(b, () => download(`/reports/gstr1/${b.dataset.csv}.csv?period=${p}`));
  });
  await load();
}
