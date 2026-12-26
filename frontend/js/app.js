import { get, session } from './api.js';
import { $, $$, html, render, toast } from './ui.js';
import { auth } from './views/auth.js';
import { dashboard } from './views/dashboard.js';
import { documents, documentView } from './views/documents.js';
import { editor } from './views/editor.js';
import { customers, items } from './views/masters.js';
import { reports } from './views/reports.js';
import { settings } from './views/settings.js';

export const app = { config: null, business: null, email: '', leave: null };

const NAV = [['', 'Home'], ['invoices', 'Invoices'], ['quotations', 'Quotations'], ['challans', 'Delivery challans'], ['notes', 'Credit and debit notes'],
  ['customers', 'Customers'], ['items', 'Items'], ['reports', 'GST and reports'], ['settings', 'Settings']];
const VIEWS = { '': dashboard, invoices: documents, quotations: documents, notes: documents, challans: documents, doc: documentView, edit: editor, new: editor, customers, items, reports, settings };
const PUBLIC = ['login', 'signup', 'forgot', 'reset'];
let run = 0;

function shell(active) {
  if (!$('.shell')) {
    render($('#root'), html`<div class="shell">
      <div class="bar"><a class="brand" href="#/"><img src="assets/logo.svg" alt="">Lune</a><button class="btn small" id="menu" aria-expanded="false">Menu</button></div>
      <div class="side" id="side"><a class="brand" href="#/"><img src="assets/logo.svg" alt="">Lune</a>
        <a class="btn primary" href="#/new/invoice">New invoice</a>
        <nav aria-label="Main">${NAV.map(([k, v]) => html`<a href="#/${k}" data-nav="${k}">${v}</a>`)}</nav>
        <div class="who"><strong id="biz"></strong><span id="mail"></span><br><button class="link" id="logout">Log out</button></div></div>
      <main class="view" id="view" tabindex="-1"></main></div>`);
    const side = $('#side'), menu = $('#menu');
    const toggle = (open) => { side.classList.toggle('open', open); menu.setAttribute('aria-expanded', open); };
    menu.onclick = (e) => { e.stopPropagation(); toggle(!side.classList.contains('open')); };
    document.addEventListener('click', (e) => { if (!side.contains(e.target) || e.target.closest('a')) toggle(false); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') toggle(false); });
    $('#logout').onclick = () => { session.token = null; app.business = null; location.hash = '#/login'; };
  }
  $('#biz').textContent = app.business.tradeName || app.business.legalName || '';
  $('#mail').textContent = app.email;
  $$('[data-nav]').forEach((a) => (a.dataset.nav === active ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
}

async function route() {
  if (app.dirty?.() && session.token && location.hash !== app.hash && !window.confirm('Leave without saving? Your changes will be lost.')) {
    history.replaceState(null, '', app.hash); return;
  }
  app.dirty = null; app.hash = location.hash;
  const mine = ++run;
  const [name = '', ...args] = location.hash.replace(/^#\/?/, '').split('?')[0].split('/').map(decodeURIComponent);
  const query = new URLSearchParams(location.hash.split('?')[1] || '');
  app.leave?.(); app.leave = null;
  try {
    app.config ||= await get('/config');
    if (PUBLIC.includes(name)) {
      if (session.token && name !== 'reset') { location.hash = '#/'; return; }
      auth($('#root'), name, args, app); return;
    }
    if (!session.token) { location.hash = '#/login'; return; }
    if (!app.business) { app.email = (await get('/me')).email; app.business = await get('/business'); }
    if (mine !== run) return;
    const view = VIEWS[name];
    shell(name === 'new' ? { quotation: 'quotations', proforma: 'quotations', delivery_challan: 'challans' }[args[0]] || 'invoices' : { doc: 'invoices', edit: 'invoices' }[name] ?? name);
    const el = $('#view').cloneNode(false); // a fresh element drops the last screen's listeners
    $('#view').replaceWith(el);
    if (!view) { render(el, html`<div class="empty"><h2>This page does not exist</h2><a class="btn" href="#/">Go to Home</a></div>`); return; }
    await view(el, { name, args, query, app });
    if (mine !== run) return;
    document.title = `${$('h1', el)?.textContent || 'Lune'} | Lune`;
    window.scrollTo(0, 0); el.focus({ preventScroll: true });
  } catch (e) {
    if (e.status === 401) return;
    console.error(e);
    const target = $('#view') || $('#root');
    render(target, html`<div class="empty"><h2>This page could not load</h2><p>${e.message}</p><button class="btn" id="retry">Try again</button></div>`);
    $('#retry').onclick = route;
  }
}
window.addEventListener('hashchange', route);
window.addEventListener('unhandledrejection', (e) => { if (e.reason?.status !== 401) toast(e.reason?.message || 'Something went wrong.', true); });
route();
