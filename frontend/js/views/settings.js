import { download, post, put, session } from '../api.js';
import { $, area, busy, field, html, options, render, select, states, toast, values } from '../ui.js';

export async function settings(el, { app }) {
  const b = app.business, cfg = app.config;
  let logo = b.logo || '';
  render(el, html`<div class="head"><h1>Settings</h1>${b.complete ? '' : html`<p>Start here. These details go on every invoice and decide which tax applies.</p>`}</div>
    <form id="biz-form" novalidate>
    <section class="panel"><h2>Business</h2><div class="grid">
      ${select('GST registration', 'registration', options(cfg.registrations, b.registration))}
      ${field('GSTIN', 'gstin', b.gstin, { maxlength: 15, style: 'text-transform:uppercase', autocomplete: 'off', hint: 'Your state fills in from this.' })}
      ${field('Legal name', 'legalName', b.legalName, { required: true, hint: 'As on your GST registration' })}${field('Trade name', 'tradeName', b.tradeName)}
      ${field('What you do', 'tagline', b.tagline, { placeholder: 'For example, metal heat treatment' })}${field('Address', 'address', b.address, { wide: true })}
      ${field('City', 'city', b.city)}${select('State', 'stateCode', states(cfg.states, b.stateCode), { hint: html`<span id="state-note" role="status"></span>` })}${field('PIN code', 'pincode', b.pincode, { inputmode: 'numeric', maxlength: 6 })}
      ${field('Phone', 'phone', b.phone, { type: 'tel' })}${field('Email', 'email', b.email, { type: 'email' })}
      <div class="field wide"><span>Logo</span><div class="filters" style="align-items:center;margin:0"><img id="logo" alt="Your logo" style="max-height:56px;max-width:180px" ${logo ? html`src="${logo}"` : html`hidden`}><input type="file" id="logo-file" accept="image/png,image/jpeg" aria-label="Choose a logo"><button type="button" class="link" id="logo-remove" ${logo ? '' : html`hidden`}>Remove</button></div><small>PNG or JPG, under 300 KB</small></div></div></section>
    <section class="panel"><h2>GST</h2><div class="grid">${select('Yearly turnover', 'turnover', options(cfg.turnover, b.turnover), { hint: 'Sets the HSN length and e-invoice reminders.' })}${field('LUT reference (ARN)', 'lut', b.lut, { hint: 'Only for exports or SEZ sales without IGST. Renew it every financial year.' })}</div></section>
    <section class="panel"><h2>Getting paid</h2><div class="grid">${field('UPI ID', 'upi', b.upi, { placeholder: 'name@bank', hint: 'Adds a QR code with the amount due.' })}${field('Bank', 'bankName', b.bankName)}${field('Account name', 'accountName', b.accountName)}${field('Account number', 'accountNumber', b.accountNumber, { autocomplete: 'off' })}${field('IFSC', 'ifsc', b.ifsc, { maxlength: 11, style: 'text-transform:uppercase' })}${field('Days to pay', 'dueDays', b.dueDays ?? 30, { type: 'number', min: 0, max: 365 })}</div></section>
    <section class="panel"><h2>Numbering</h2><div class="grid">${field('Next invoice number', 'nextInvoice', b.nextInvoice, { type: 'number', min: 1, hint: `For ${b.fy}. Raise it to continue from another system.` })}
      ${Object.entries(cfg.docTypes).map(([k, v]) => field(`${v} prefix`, `p_${k}`, b.prefixes[k], { maxlength: 4, style: 'text-transform:uppercase' }))}</div><p class="muted small" style="margin-top:12px" id="sample"></p></section>
    <section class="panel"><h2>On every document</h2><div class="grid">${field('Authorised signatory', 'signatory', b.signatory)}${area('Terms', 'terms', b.terms)}${area('Notes for the customer', 'notes', b.notes)}</div></section>
    <p class="form-error" role="alert" style="margin-bottom:12px"></p><button class="btn primary">Save settings</button></form>
    <form id="pw-form" class="panel" style="margin-top:34px"><h2>Change password</h2><input type="email" value="${app.email}" autocomplete="username" hidden><div class="grid">${field('Current password', 'current', '', { type: 'password', required: true, autocomplete: 'current-password' })}${field('New password', 'password', '', { type: 'password', required: true, autocomplete: 'new-password', hint: 'At least 8 characters' })}</div><button class="btn" style="margin-top:16px">Change password</button><p class="muted small" style="margin-top:8px">This logs you out on your other devices.</p></form>
    <section class="panel"><h2>Backup</h2><p class="muted small" style="margin-bottom:12px">Download your business details, customers, items and every document in one file. Keep it somewhere safe.</p><button class="btn" id="backup">Download backup</button></section>`);
  $('#backup', el).onclick = (e) => busy(e.target, () => download('/export'));

  const form = $('#biz-form', el);
  const sync = (e) => {
    const reg = form.registration.value, code = form.gstin.value.trim().slice(0, 2), known = reg !== 'unregistered' && cfg.states[code];
    form.gstin.closest('.field').hidden = reg === 'unregistered';
    // Only a change to the GSTIN itself fills in the state. Otherwise a state the user picks would jump back.
    if (known && ['gstin', 'registration'].includes(e?.target.name)) form.stateCode.value = code;
    $('#state-note', el).textContent = known && form.stateCode.value !== code ? `Your GSTIN starts with ${code}, which is ${known}. Correct the GSTIN or the state.` : '';
    $('#sample', el).textContent = `Your next invoice will be ${(form.p_invoice.value || 'INV').toUpperCase()}/${b.fy}/${String(form.nextInvoice.value || 1).padStart(4, '0')}. Numbers restart each April.`;
  };
  form.addEventListener('input', sync); sync();
  const showLogo = (v) => { logo = v; const i = $('#logo', el); i.hidden = !v; if (v) i.src = v; $('#logo-remove', el).hidden = !v; };
  $('#logo-file', el).onchange = (e) => {
    const f = e.target.files[0]; if (!f) return;
    if (f.size > 300 * 1024) { toast('This logo is over 300 KB. Choose a smaller file.', true); e.target.value = ''; return; }
    const r = new FileReader(); r.onload = () => showLogo(r.result); r.readAsDataURL(f);
  };
  $('#logo-remove', el).onclick = () => { showLogo(''); $('#logo-file', el).value = ''; };
  form.onsubmit = async (e) => {
    e.preventDefault();
    const v = values(form), err = $('.form-error', form), first = !b.complete, btn = $('.btn.primary', form);
    err.textContent = ''; btn.disabled = true;
    if (String(v.nextInvoice) === String(b.nextInvoice)) delete v.nextInvoice; // unchanged: another tab may have issued since
    v.prefixes = Object.fromEntries(Object.keys(cfg.docTypes).map((k) => [k, v[`p_${k}`]]));
    try {
      app.business = await put('/business', { ...v, logo });
      toast('Settings saved');
      if (first && app.business.complete) location.hash = '#/'; else await settings(el, { app });
      $('#biz').textContent = app.business.tradeName || app.business.legalName;
    } catch (x) { err.textContent = x.message; } finally { btn.disabled = false; }
  };
  $('#pw-form', el).onsubmit = (e) => { e.preventDefault(); busy($('.btn', e.target), async () => { session.token = (await post('/change-password', values(e.target))).token; e.target.reset(); toast('Password changed'); }); };
}
