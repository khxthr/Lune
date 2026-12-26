// On the same server as the backend this stays '/api'. If you host the frontend elsewhere,
// set the full backend address here, and that site's address in ALLOWED_ORIGINS.
export const API = '/api';
const KEY = 'lune_auth_token';

export const session = {
  get token() { try { return localStorage.getItem(KEY); } catch { return this.memory; } },
  set token(v) { this.memory = v; try { v ? localStorage.setItem(KEY, v) : localStorage.removeItem(KEY); } catch { /* private mode */ } },
};

/** Unsaved work in this tab, so that an ended session or a reload does not lose it. */
export const rescue = {
  save(v) { try { sessionStorage.setItem('lune_unsaved', JSON.stringify(v)); } catch { /* storage is full or off */ } },
  read() { try { return JSON.parse(sessionStorage.getItem('lune_unsaved')); } catch { return null; } },
  clear() { try { sessionStorage.removeItem('lune_unsaved'); } catch { /* nothing kept */ } },
};

export class ApiError extends Error {
  constructor(message, status, errors = []) { super(message); this.status = status; this.errors = errors; }
}

async function call(method, path, data) {
  let res;
  try {
    res = await fetch(API + path, {
      method,
      headers: { ...(data ? { 'Content-Type': 'application/json' } : {}), ...(session.token ? { Authorization: `Bearer ${session.token}` } : {}) },
      body: data ? JSON.stringify(data) : undefined,
    });
  } catch {
    throw new ApiError('Lune cannot reach its server. Check that it is running, then try again.', 0);
  }
  if (!res.ok) {
    const e = await res.json().catch(() => ({}));
    if (res.status === 401 && session.token) { session.token = null; location.hash = '#/login'; }
    throw new ApiError(e.error || 'The server could not complete this.', res.status, e.errors);
  }
  return res;
}

const json = (method) => async (path, data) => (await call(method, path, data)).json();
export const get = json('GET'), post = json('POST'), put = json('PUT'), del = json('DELETE');

export async function download(path) {
  const res = await call('GET', path);
  const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') || '')?.[1] || 'download';
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(await res.blob()), download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
