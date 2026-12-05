/* Small UI helpers: escaping, labels, badges, modal, toast, forms. */
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const LABELS = {
  // verdicts
  SAFE: 'Safe', WARNING: 'Warning', UNSAFE: 'Unsafe', FAILED: 'Not verified',
  // meal states
  DRAFT: 'Draft', INGREDIENTS_INCOMPLETE: 'Ingredients missing', READY_FOR_VERIFICATION: 'Ready to check', VERIFYING: 'Checking',
  APPROVED: 'Approved', REJECTED: 'Rejected', ARCHIVED: 'Archived',
  // allergy profile
  SUBMITTED: 'Submitted', UNDER_REVIEW: 'Under review', VERIFIED: 'Verified', NEEDS_UPDATE: 'Needs update', SUPERSEDED: 'Superseded',
  // plans
  GENERATING: 'Generating', GENERATED: 'Generated', DIETITIAN_REVIEW: 'Dietitian review', SUBMITTED_FOR_DOCTOR: 'Sent to doctor',
  DOCTOR_REVIEW: 'Doctor review', MODIFICATION_REQUIRED: 'Changes requested', ACTIVE: 'Active', SUSPENDED: 'Suspended', EXPIRED: 'Expired', REVOKED: 'Revoked',
  // orders
  ORDERED: 'Ordered', SAFETY_RECHECK: 'Safety recheck', CLEARED_FOR_PREPARATION: 'Cleared to cook', PREPARING: 'Cooking',
  PREPARATION_COMPLETED: 'Cooked', FINAL_VERIFICATION: 'Final check', READY_FOR_DELIVERY: 'Ready to deliver', DELIVERED: 'Delivered',
  CONSUMED: 'Eaten', PARTIALLY_CONSUMED: 'Partly eaten', ESCALATED: 'Escalated', CANCELLED: 'Cancelled',
  // runs
  PENDING: 'Pending', COMPLETED: 'Completed', REQUIRES_REVIEW: 'Needs review',
  // allergy
  confirmed: 'Confirmed', suspected: 'Suspected', unverified: 'Unverified', ruled_out: 'Ruled out', inactive: 'Inactive',
  known_allergies: 'Known allergies', no_known_allergy: 'No known allergy', unknown: 'Unknown', incomplete: 'Incomplete',
  // categories
  breakfast: 'Breakfast', morning_snack: 'Morning snack', lunch: 'Lunch', afternoon_snack: 'Afternoon snack', dinner: 'Dinner', night_snack: 'Night snack', therapeutic: 'Therapeutic',
  // nutrients
  energy_kcal: 'Energy', protein_g: 'Protein', carbohydrate_g: 'Carbohydrate', fat_g: 'Fat', sodium_mg: 'Sodium', fluid_ml: 'Fluid', potassium_mg: 'Potassium', phosphorus_mg: 'Phosphorus',
  // roles
  physician: 'Physician', dietitian: 'Dietitian', nurse: 'Nurse', kitchen: 'Kitchen staff', admin: 'Administrator', auditor: 'Auditor',
};
const label = (k) => LABELS[k] || String(k ?? '').replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());

const TONE = {
  SAFE: 'green', APPROVED: 'green', VERIFIED: 'green', ACTIVE: 'green', CONSUMED: 'green', DELIVERED: 'green', READY_FOR_DELIVERY: 'green', CLEARED_FOR_PREPARATION: 'green', COMPLETED: 'green', confirmed: 'red',
  WARNING: 'amber', UNDER_REVIEW: 'amber', SUBMITTED: 'amber', SUBMITTED_FOR_DOCTOR: 'amber', DOCTOR_REVIEW: 'amber', DIETITIAN_REVIEW: 'blue', MODIFICATION_REQUIRED: 'amber',
  NEEDS_UPDATE: 'amber', SUSPENDED: 'amber', PARTIALLY_CONSUMED: 'amber', SAFETY_RECHECK: 'blue', FINAL_VERIFICATION: 'blue', PREPARING: 'blue', PREPARATION_COMPLETED: 'blue', suspected: 'amber', unverified: 'amber',
  INGREDIENTS_INCOMPLETE: 'amber', READY_FOR_VERIFICATION: 'blue', REQUIRES_REVIEW: 'amber',
  UNSAFE: 'red', REJECTED: 'red', ESCALATED: 'red', REVOKED: 'red', FAILED: 'red', critical: 'red', severe: 'red',
  moderate: 'amber', warning: 'amber', mild: 'gray', info: 'blue', ruled_out: 'gray',
};
const badge = (k, text) => `<span class="tag tag-${TONE[k] || 'gray'}">${esc(text ?? label(k))}</span>`;
const verdictTag = (c) => badge(c || 'FAILED', (c || 'FAILED') === 'FAILED' ? 'Not verified' : c);

const fmtDate = (s) => s ? new Date(s).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '—';
const fmtTime = (s) => s ? new Date(s).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—';
const fmtNum = (v, d = 0) => (v === null || v === undefined || v === '') ? '—' : Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
const today = () => new Date().toISOString().slice(0, 10);
const age = (dob) => { if (!dob) return ''; const b = new Date(dob), n = new Date(); let a = n.getFullYear() - b.getFullYear(); if (n < new Date(n.getFullYear(), b.getMonth(), b.getDate())) a--; return a; };
const qs = (k) => new URLSearchParams(location.search).get(k);
const UNITS = { energy_kcal: 'kcal', protein_g: 'g', carbohydrate_g: 'g', fat_g: 'g', sodium_mg: 'mg' };

function toast(msg, kind = 'ok') {
  const el = document.createElement('div');
  const tone = kind === 'error' ? 'border-red-300 bg-red-50 text-red-900' : 'border-slate-200 bg-white text-slate-800';
  el.className = `max-w-sm rounded-md border shadow-sm px-4 py-3 text-sm ${tone}`;
  el.textContent = msg;
  $('#toast').appendChild(el);
  setTimeout(() => el.remove(), kind === 'error' ? 7000 : 3500);
}

/* Run an async action from a button: disables it, shows errors as a toast. */
async function act(btn, fn, okMsg) {
  if (btn) btn.disabled = true;
  try {
    const r = await fn();
    if (okMsg) toast(okMsg);
    return r;
  } catch (e) {
    toast(e.message || 'Something went wrong', 'error');
    return undefined;
  } finally {
    if (btn) btn.disabled = false;
  }
}

function modal(title, bodyHtml, { onSubmit, submitText = 'Save', danger = false, wide = false } = {}) {
  const root = $('#modalRoot');
  root.innerHTML = `
    <div class="fixed inset-0 z-40 bg-slate-900/40 flex items-start md:items-center justify-center p-4 overflow-y-auto">
      <form class="card w-full ${wide ? 'max-w-3xl' : 'max-w-lg'} shadow-xl" id="modalForm">
        <div class="card-head"><h2>${esc(title)}</h2><button type="button" class="btn btn-sm btn-ghost" data-close>Close</button></div>
        <div class="card-pad space-y-4">${bodyHtml}<p class="text-sm text-red-700 hidden" id="modalErr"></p></div>
        ${onSubmit ? `<div class="px-5 py-3 border-t border-slate-100 flex justify-end gap-2"><button type="button" class="btn" data-close>Cancel</button><button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" type="submit">${esc(submitText)}</button></div>` : ''}
      </form>
    </div>`;
  const close = () => { root.innerHTML = ''; };
  $$('[data-close]', root).forEach((b) => b.onclick = close);
  const form = $('#modalForm', root);
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!onSubmit) return;
    const btn = form.querySelector('[type=submit]');
    btn.disabled = true;
    $('#modalErr').classList.add('hidden');
    try {
      const keep = await onSubmit(formData(form), form);
      if (keep !== true) close();
    } catch (ex) {
      $('#modalErr').textContent = ex.message || 'Something went wrong';
      $('#modalErr').classList.remove('hidden');
    } finally { btn.disabled = false; }
  };
  return { root, form, close };
}

function formData(form) {
  const out = {};
  $$('input,select,textarea', form).forEach((el) => {
    if (!el.name) return;
    if (el.type === 'checkbox') out[el.name] = el.checked;
    else if (el.multiple) out[el.name] = Array.from(el.selectedOptions).map((o) => o.value);
    else out[el.name] = el.value.trim();
  });
  return out;
}

const field = (name, lbl, { type = 'text', value = '', required = false, placeholder = '', step } = {}) =>
  `<div><label>${esc(lbl)}</label><input name="${name}" type="${type}" value="${esc(value)}" ${required ? 'required' : ''} ${step ? `step="${step}"` : ''} placeholder="${esc(placeholder)}"></div>`;
const selectField = (name, lbl, options, { value = '', required = false, empty } = {}) =>
  `<div><label>${esc(lbl)}</label><select name="${name}" ${required ? 'required' : ''}>${empty !== undefined ? `<option value="">${esc(empty)}</option>` : ''}${options.map(([v, t]) => `<option value="${esc(v)}" ${String(v) === String(value) ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select></div>`;
const textArea = (name, lbl, { value = '', required = false, placeholder = '' } = {}) =>
  `<div><label>${esc(lbl)}</label><textarea name="${name}" rows="3" ${required ? 'required' : ''} placeholder="${esc(placeholder)}">${esc(value)}</textarea></div>`;

function table(cols, rows, emptyText = 'Nothing to show yet.') {
  if (!rows.length) return `<div class="empty">${esc(emptyText)}</div>`;
  return `<div class="overflow-x-auto"><table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}

function pageHeader(title, subtitle = '', actions = '') {
  return `<div class="flex flex-wrap items-start justify-between gap-3 mb-5"><div><h1>${esc(title)}</h1>${subtitle ? `<p class="muted mt-0.5">${subtitle}</p>` : ''}</div><div class="flex flex-wrap gap-2">${actions}</div></div>`;
}

function tabs(id, items, active) {
  return `<div class="tabs" id="${id}">${items.map(([k, t]) => `<div class="tab ${k === active ? 'active' : ''}" data-tab="${k}">${esc(t)}</div>`).join('')}</div>`;
}
function bindTabs(id, onChange) {
  $$(`#${id} .tab`).forEach((t) => t.onclick = () => { $$(`#${id} .tab`).forEach((x) => x.classList.remove('active')); t.classList.add('active'); onChange(t.dataset.tab); });
}

/* Searchable picker built on a datalist: returns id for the chosen label. */
function pickerHtml(name, lbl, items, { placeholder = 'Start typing…', required = false } = {}) {
  const listId = `dl_${name}_${Math.random().toString(36).slice(2, 7)}`;
  return `<div><label>${esc(lbl)}</label><input name="${name}_label" list="${listId}" placeholder="${esc(placeholder)}" ${required ? 'required' : ''} autocomplete="off">
    <datalist id="${listId}">${items.map(([, t]) => `<option value="${esc(t)}"></option>`).join('')}</datalist></div>`;
}
function pickId(items, labelText) {
  const hit = items.find(([, t]) => t === labelText);
  return hit ? hit[0] : null;
}

const NUTRIENT_ORDER = ['energy_kcal', 'protein_g', 'carbohydrate_g', 'fat_g', 'sodium_mg'];
function nutrientTable(nutrients) {
  const keys = NUTRIENT_ORDER.filter((k) => nutrients && nutrients[k]).concat(Object.keys(nutrients || {}).filter((k) => !NUTRIENT_ORDER.includes(k)));
  if (!keys.length) return '<div class="empty">No nutrition data.</div>';
  return table(['Nutrient', 'Amount', 'Data quality'], keys.map((k) => {
    const n = nutrients[k] || {};
    return [esc(label(k)), n.value === null || n.value === undefined ? '<span class="muted">Unknown</span>' : `${fmtNum(n.value, 1)} ${esc(n.unit || UNITS[k] || '')}`, badge(n.status === 'VERIFIED' ? 'SAFE' : 'WARNING', label(n.status || 'UNKNOWN'))];
  }));
}

const ROUTES = {};
function route(name, fn) { ROUTES[name] = fn; }
