/* Thin fetch wrapper. All safety logic is on the server; the browser only displays and submits. */
const API = {
  tokenKey: 'at_access',
  refreshKey: 'at_refresh',

  getToken() { return localStorage.getItem(this.tokenKey); },
  setTokens(access, refresh) {
    localStorage.setItem(this.tokenKey, access);
    if (refresh) localStorage.setItem(this.refreshKey, refresh);
  },
  clear() {
    localStorage.removeItem(this.tokenKey);
    localStorage.removeItem(this.refreshKey);
    localStorage.removeItem('at_user');
  },

  async refresh() {
    const refresh = localStorage.getItem(this.refreshKey);
    if (!refresh) return false;
    const res = await fetch('/api/v1/auth/refresh/', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh })
    });
    if (!res.ok) return false;
    const body = await res.json().catch(() => ({}));
    const d = body.data || body;
    if (!d.access) return false;
    this.setTokens(d.access, d.refresh);
    return true;
  },

  async request(path, options = {}, retried = false) {
    const headers = Object.assign({ 'Content-Type': 'application/json' }, options.headers || {});
    const token = this.getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    let res;
    try {
      res = await fetch(path, { ...options, headers, credentials: 'omit' });
    } catch (e) {
      throw new Error('The server could not be reached. Check your connection and try again.');
    }
    if (res.status === 401 && !retried && !path.includes('/auth/login/')) {
      if (await this.refresh()) return this.request(path, options, true);
      this.clear();
      location.href = '/login/?next=' + encodeURIComponent(location.pathname + location.search);
      throw new Error('Your session has ended. Please sign in again.');
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.success === false) {
      const err = new Error(data?.error?.message || data?.detail || res.statusText || 'Request failed');
      err.status = res.status;
      err.code = data?.error?.code;
      throw err;
    }
    return data;
  },

  get(path) { return this.request(path); },
  post(path, body) { return this.request(path, { method: 'POST', body: JSON.stringify(body || {}) }); },
  patch(path, body) { return this.request(path, { method: 'PATCH', body: JSON.stringify(body || {}) }); },
  del(path) { return this.request(path, { method: 'DELETE' }); },

  /* Fetch a whole list endpoint in one go (lists are paginated at 25 by default). */
  async all(path, max = 500) {
    const sep = path.includes('?') ? '&' : '?';
    const res = await this.get(`${path}${sep}page_size=${max}`);
    return res.data || [];
  }
};
