/* App shell: sign-in check, role-aware navigation and a tiny path router. */
let ME = null;
const hasRole = (...roles) => !!ME && (ME.is_superuser || roles.some((r) => (ME.roles || []).includes(r)));

const NAV = [
  ['home', 'Home', null],
  ['patients', 'Patients', null],
  ['check', 'Check a meal', ['physician', 'dietitian', 'nurse', 'kitchen', 'admin']],
  ['meals', 'Meals and recipes', ['physician', 'dietitian', 'kitchen', 'admin']],
  ['plans', 'Diet plans', ['physician', 'dietitian', 'admin']],
  ['approvals', 'Plan approvals', ['physician']],
  ['kitchen', 'Kitchen orders', ['kitchen', 'dietitian', 'physician', 'admin', 'nurse']],
  ['ward', 'Ward and intake', ['nurse', 'dietitian', 'physician', 'admin']],
  ['alerts', 'Alerts', null],
  ['knowledge', 'Ingredients', ['physician', 'dietitian', 'admin', 'kitchen']],
  ['rules', 'Diets and rules', ['physician', 'dietitian', 'admin']],
  ['reports', 'Reports and audit', ['physician', 'admin', 'auditor', 'dietitian']],
  ['users', 'Users', ['admin']],
];


function renderNav(active) {
  $('#nav').innerHTML = NAV.filter(([, , roles]) => !roles || hasRole(...roles))
    .map(([k, t]) => `<a class="nav-link ${k === active ? 'active' : ''}" href="/${k}/">${esc(t)}</a>`).join('');
}

async function refreshAlertCount() {
  try {
    const res = await API.get('/api/v1/alerts/?is_acknowledged=false&page_size=1');
    const n = res.meta ? res.meta.count : (res.data || []).filter((a) => !a.is_acknowledged).length;
    $('#alertCount').textContent = n;
    $('#alertBell').className = `tag ${n ? 'tag-red' : 'tag-gray'} no-underline hover:no-underline`;
  } catch (e) { /* non-critical */ }
}

async function boot() {
  if (!API.getToken()) { location.href = '/login/?next=' + encodeURIComponent(location.pathname + location.search); return; }
  try {
    ME = (await API.get('/api/v1/auth/me/')).data;
  } catch (e) { return; }
  $('#userName').textContent = `${ME.first_name} ${ME.last_name}`.trim() || ME.email;
  $('#userRole').textContent = (ME.roles || []).map(label).join(', ');
  $('#logoutBtn').onclick = async () => { try { await API.post('/api/v1/auth/logout/'); } catch (e) { /* ignore */ } API.clear(); location.href = '/login/'; };
  $('#menuBtn').onclick = () => $('#sidebar').classList.toggle('hidden');

  const parts = location.pathname.split('/').filter(Boolean);
  const section = parts[0] || 'home';
  renderNav(section);
  refreshAlertCount();
  const entry = NAV.find(([k]) => k === section);
  if (entry && entry[2] && !hasRole(...entry[2])) {
    $('#page').innerHTML = `<div class="card card-pad"><h2>This page is not part of your role</h2><p class="muted mt-1">Your account does not have access to ${esc(entry[1])}. Use the menu to see the pages you can open.</p></div>`;
    return;
  }
  const fn = ROUTES[section] || ROUTES.home;
  try {
    await fn(parts.slice(1), $('#page'));
  } catch (e) {
    $('#page').innerHTML = `<div class="card card-pad"><h2>This page could not be loaded</h2><p class="muted mt-1">${esc(e.message)}</p></div>`;
  }
}

document.addEventListener('DOMContentLoaded', boot);
