import { post, rescue, session } from '../api.js';
import { $, field, html, render, toast, values } from '../ui.js';

export function auth(root, name, args, app) {
  const mail = app.config.emailEnabled;
  const pass = (label, n, auto, hint) => field(label, n, '', { type: 'password', required: true, autocomplete: auto, hint });
  const email = field('Email', 'email', '', { type: 'email', required: true, autocomplete: 'username' });
  const forms = {
    login: ['Log in', [email, pass('Password', 'password', 'current-password')], 'Log in',
      html`<p>${mail ? html`<a href="#/forgot">Forgot password?</a><br>` : ''}New to Lune? <a href="#/signup">Create an account</a></p>`],
    signup: ['Create your account', [email, pass('Password', 'password', 'new-password', 'At least 8 characters'), pass('Confirm password', 'again', 'new-password')], 'Create account',
      html`<p>Already have an account? <a href="#/login">Log in</a></p>`],
    forgot: ['Reset your password', mail ? [html`<p class="muted">Enter your email and Lune will send you a link to choose a new password.</p>`, email] : [html`<p>Password reset by email is not set up on this server. Ask the person who runs it.</p>`],
      mail ? 'Send reset link' : '', html`<p><a href="#/login">Back to log in</a></p>`],
    reset: ['Choose a new password', [pass('New password', 'password', 'new-password', 'At least 8 characters'), pass('Confirm password', 'again', 'new-password')], 'Save password', ''],
  };
  const [title, fields, action, foot] = forms[name];
  document.title = `${title} | Lune`;
  render(root, html`<div class="auth"><div class="left"><a class="brand" href="/"><img src="assets/logo.svg" alt="">Lune</a>
    <p>Bill it right. Get paid. File on time.</p><small>GST billing for Indian businesses</small></div>
    <main><form><h1>${title}</h1>${fields}<p class="form-error" role="alert"></p>${action ? html`<button class="btn primary">${action}</button>` : ''}${foot}</form></main></div>`);
  $('.auth main').style.display = 'grid';
  $('form', root).onsubmit = async (e) => {
    e.preventDefault();
    const v = values(e.target), b = $('.btn', e.target), err = $('.form-error', root);
    err.textContent = '';
    if ('again' in v && v.again !== v.password) { err.textContent = 'The two passwords do not match.'; return; }
    b.disabled = true;
    try {
      if (name === 'login' || name === 'signup') {
        session.token = (await post(`/${name}`, v)).token;
        app.business = null;
        const kept = rescue.read();
        location.hash = name === 'signup' ? '#/settings' : kept?.email === v.email.trim().toLowerCase() ? kept.hash : '#/';
      } else if (name === 'forgot') {
        const r = await post('/forgot-password', v);
        render(e.target, html`<h1>Check your email</h1><p>${r.message}</p><p><a href="#/login">Back to log in</a></p>`);
      } else {
        toast((await post('/reset-password', { token: args[0], password: v.password })).message);
        session.token = null; location.hash = '#/login';
      }
    } catch (x) { err.textContent = x.message; } finally { b.disabled = false; }
  };
}
