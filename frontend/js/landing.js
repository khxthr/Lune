import { inr } from './ui.js';

const pos = document.getElementById('pos');
const taxable = 20000, rate = 18;
const REASON = {
  same: 'The buyer is in the same state as the seller, so the tax is split between CGST and SGST.',
  other: 'The buyer is in another state, so the whole tax is IGST.',
  export: 'An export under a letter of undertaking is zero-rated, so no tax is added.',
};

function draw() {
  const kind = pos.value === '33' ? 'same' : pos.value === '96' ? 'export' : 'other';
  const tax = kind === 'export' ? 0 : taxable * rate / 100;
  const rows = kind === 'same' ? [['CGST 9%', tax / 2], ['SGST 9%', tax / 2]] : [[kind === 'other' ? 'IGST 18%' : 'IGST', tax]];
  document.getElementById('demo-totals').innerHTML = [['Taxable value', taxable], ...rows, ['Total', taxable + tax]]
    .map(([k, v], i, all) => `<div class="${i === all.length - 1 ? 'sum' : ''}"><dt>${k}</dt><dd>${inr(v, i === all.length - 1)}</dd></div>`).join('');
  document.getElementById('demo-why').textContent = REASON[kind];
}
pos.addEventListener('change', draw);
draw();
