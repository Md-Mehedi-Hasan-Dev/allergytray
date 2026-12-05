/* Pages: meals, diet plans, approvals, kitchen, ward, alerts, ingredients, rules, reports, users. */

const CATEGORIES = ['breakfast', 'morning_snack', 'lunch', 'afternoon_snack', 'dinner', 'night_snack', 'therapeutic'];

/* ------------------------------------------------------------------ meals */
route('meals', async (parts, el) => {
  if (parts[0] === 'new') return mealForm(el);
  if (parts[0]) return mealDetail(parts[0], el);
  const meals = await API.all('/api/v1/meals/');
  el.innerHTML = `${pageHeader('Meals and recipes', 'The status shows the result of the latest check. Every patient-specific decision re-checks the meal for that patient.',
    hasRole('dietitian', 'admin', 'physician') ? '<a class="btn btn-primary" href="/meals/new/">New meal</a>' : '')}
    <div class="card"><div class="p-3 border-b border-slate-100 grid sm:grid-cols-[1fr_200px_200px] gap-2">
      <input id="q" placeholder="Search meals">
      <select id="cat"><option value="">All meal times</option>${CATEGORIES.map((c) => `<option value="${c}">${label(c)}</option>`).join('')}</select>
      <select id="st"><option value="">Any status</option>${['SAFE', 'WARNING', 'UNSAFE', 'APPROVED', 'READY_FOR_VERIFICATION', 'INGREDIENTS_INCOMPLETE', 'REJECTED'].map((c) => `<option value="${c}">${label(c)}</option>`).join('')}</select>
    </div><div id="list"></div></div>`;
  const draw = () => {
    const q = $('#q').value.toLowerCase(), c = $('#cat').value, s = $('#st').value;
    const rows = meals.filter((m) => (!q || m.name.toLowerCase().includes(q)) && (!c || m.category === c) && (!s || m.status === s));
    $('#list').innerHTML = table(['Meal', 'Meal time', 'Ingredients', 'Recipe', 'Status'], rows.map((m) => {
      const ings = (m.current_version && m.current_version.ingredients) || [];
      return [`<a class="font-medium" href="/meals/${m.id}/">${esc(m.name)}</a>`, esc(label(m.category)),
        `<span class="text-xs">${esc(ings.map((i) => i.ingredient_name).join(', '))}</span>`, `v${m.current_version_number}`, badge(m.status)];
    }), 'No meals match.');
  };
  draw();
  ['q', 'cat', 'st'].forEach((i) => $('#' + i).oninput = draw);
});

async function mealDetail(id, el) {
  const [m, nut, ings, runs, trans] = await Promise.all([
    API.get(`/api/v1/meals/${id}/`).then((r) => r.data),
    API.get(`/api/v1/nutrition/meals/${id}/`).then((r) => r.data).catch(() => null),
    API.all('/api/v1/ingredients/'),
    API.get(`/api/v1/verification/?meal=${id}&page_size=8`).then((r) => r.data),
    API.get(`/api/v1/transitions/?entity_type=meal&entity_id=${id}&page_size=12`).then((r) => r.data),
  ]);
  const v = m.current_version || {};
  const ingItems = ings.map((i) => [i.id, i.canonical_name]);
  const canEdit = hasRole('dietitian', 'admin', 'physician');
  const decisions = [];
  if (canEdit && ['SAFE', 'WARNING'].includes(m.status)) decisions.push(['approve', 'Approve meal']);
  if (canEdit && ['WARNING', 'UNSAFE', 'VERIFYING'].includes(m.status)) decisions.push(['reject', 'Reject meal']);
  if (canEdit && ['REJECTED', 'APPROVED'].includes(m.status)) decisions.push(['reopen', 'Re-open for checking']);
  el.innerHTML = `
    ${pageHeader(m.name, `${label(m.category)} · recipe version ${m.current_version_number} · ${esc(v.serving_size || '')}`,
      `${decisions.map(([d, t]) => `<button class="btn ${d === 'reject' ? 'btn-danger' : ''}" data-decision="${d}">${t}</button>`).join('')}
       ${canEdit ? '<button class="btn" id="newVersion">New recipe version</button>' : ''}<a class="btn btn-primary" href="/check/?meal=${id}">Check for a patient</a>`)}
    <div class="mb-4 flex items-center gap-2 text-sm"><span class="muted">Status:</span> ${badge(m.status)}
      ${m.status === 'UNSAFE' ? '<span class="text-xs text-red-700">An unsafe meal can only be rejected or changed. It can never be approved.</span>' : ''}
      ${v.verification_invalidated ? '<span class="tag tag-amber">recipe changed since last check</span>' : ''}</div>
    <div class="grid lg:grid-cols-3 gap-4">
      <div class="lg:col-span-2 space-y-4">
        <div class="card">
          <div class="card-head"><h2>Recipe</h2>${canEdit ? '<button class="btn btn-sm" id="addIng">Add ingredient</button>' : ''}</div>
          ${table(['Ingredient', 'Quantity', 'Note'], (v.ingredients || []).map((i) => [esc(i.ingredient_name), `${fmtNum(i.quantity, 1)} ${esc(i.unit)}`, esc(i.preparation_note || '')]), 'No ingredients yet. A meal without ingredients cannot be checked.')}
          <div class="px-5 py-3 border-t border-slate-100 text-sm"><span class="muted">Cooking method:</span> ${esc(v.cooking_method || '—')}</div>
        </div>
        <div class="card">
          <div class="card-head"><div><h2>Cross-contact</h2><p class="text-xs muted">Shared equipment or “may contain” risks. Until someone reviews this, the meal cannot be Safe.</p></div>
            ${canEdit || hasRole('kitchen') ? '<button class="btn btn-sm" id="ccBtn">Review</button>' : ''}</div>
          <div class="px-5 py-3 text-sm">${v.cross_contact_reviewed ? `<span class="tag tag-green">Reviewed</span> <span class="muted text-xs">${fmtTime(v.cross_contact_reviewed_at)}</span>` : '<span class="tag tag-amber">Not reviewed</span>'}</div>
          ${(v.cross_contact_declarations || []).length ? table(['Allergen', 'Risk', 'Shared equipment', 'Note'], v.cross_contact_declarations.map((d) => [esc((ingItems.find(([i]) => i === d.allergen_ingredient) || [, d.allergen_ingredient])[1]), esc(label(d.risk_level)), d.shared_equipment ? 'Yes' : 'No', esc(d.declaration_text)])) : ''}
        </div>
        <div class="card">
          <div class="card-head"><h2>Recent checks of this meal</h2></div>
          ${table(['Patient', 'Result', 'When'], runs.map((r) => [esc(r.patient_name), verdictTag(r.classification), `<a href="/check/?run=${r.id}">${fmtTime(r.created_at)}</a>`]), 'Not checked yet.')}
        </div>
      </div>
      <div class="space-y-4">
        <div class="card"><div class="card-head"><h2>Nutrition per serving</h2></div>${nut ? nutrientTable(nut.nutrients) : '<div class="empty">Not available</div>'}
          <p class="px-5 py-3 text-xs muted border-t border-slate-100">Computed from ingredient quantities. If any ingredient lacks a value the total is shown as unknown, never as zero.</p></div>
        <div class="card"><div class="card-head"><h2>Status history</h2></div>
          <ul class="card-pad space-y-2 text-xs">${trans.map((t) => `<li><span class="font-medium">${esc(label(t.previous_state))} → ${esc(label(t.new_state))}</span><br><span class="muted">${fmtTime(t.created_at)} · ${esc(t.actor_name)} · ${esc(t.reason)}</span></li>`).join('') || '<li class="muted">No changes yet.</li>'}</ul></div>
      </div>
    </div>`;
  const reload = () => mealDetail(id, el);
  $$('[data-decision]').forEach((b) => b.onclick = () => {
    const d = b.dataset.decision;
    modal(b.textContent, `${textArea('reason', m.status === 'WARNING' && d === 'approve' ? 'Clinical review note (required for a Warning meal)' : 'Note', { required: m.status === 'WARNING' && d === 'approve' })}`, {
      submitText: b.textContent, danger: d === 'reject',
      onSubmit: async (f) => { await API.post(`/api/v1/meals/${id}/decision/`, { decision: d, reason: f.reason }); toast('Meal updated'); reload(); },
    });
  });
  if ($('#addIng')) $('#addIng').onclick = () => modal('Add ingredient', `
      ${pickerHtml('ingredient', 'Ingredient', ingItems, { required: true })}
      <div class="grid grid-cols-2 gap-3">${field('quantity', 'Quantity', { type: 'number', step: 'any', required: true })}${selectField('unit', 'Unit', [['g', 'g'], ['ml', 'ml'], ['piece', 'piece']])}</div>
      <p class="text-xs muted">Changing the recipe marks the last check as out of date.</p>`, {
    onSubmit: async (d) => {
      const ing = pickId(ingItems, d.ingredient_label);
      if (!ing) throw new Error('Pick an ingredient from the list.');
      await API.post(`/api/v1/meals/${id}/ingredients/`, { ingredients: [{ ingredient: ing, quantity: d.quantity, unit: d.unit }] }); toast('Ingredient added'); reload();
    },
  });
  if ($('#newVersion')) $('#newVersion').onclick = () => modal('New recipe version', `${field('serving_size', 'Serving size', { value: v.serving_size })}${field('cooking_method', 'Cooking method', { value: v.cooking_method })}<p class="text-xs muted">The ingredients are copied. The new version must be checked again before use.</p>`, {
    onSubmit: async (d) => { await API.post(`/api/v1/meals/${id}/versions/`, d); toast('New version created'); reload(); },
  });
  if ($('#ccBtn')) $('#ccBtn').onclick = () => modal('Cross-contact review', `
      <p class="text-sm">Record what the kitchen knows about shared equipment and “may contain” risks for this recipe.</p>
      ${pickerHtml('allergen', 'Allergen at risk (leave empty if there is none)', ingItems)}
      <div class="grid grid-cols-2 gap-3">${selectField('risk_level', 'Risk', [['possible', 'Possible'], ['significant', 'Significant'], ['confirmed', 'Confirmed']])}
      <div><label>Shared equipment</label><label class="text-sm font-normal text-slate-700"><input type="checkbox" name="shared_equipment"> Yes</label></div></div>
      ${textArea('declaration_text', 'Note')}`, {
    submitText: 'Save review',
    onSubmit: async (d) => {
      const decl = [];
      if (d.allergen_label) {
        const ing = pickId(ingItems, d.allergen_label);
        if (!ing) throw new Error('Pick the allergen from the list.');
        decl.push({ allergen_ingredient: ing, risk_level: d.risk_level, shared_equipment: d.shared_equipment, declaration_text: d.declaration_text });
      }
      await API.post(`/api/v1/meals/${id}/cross-contact/`, { declarations: decl }); toast('Cross-contact review saved'); reload();
    },
  });
}

async function mealForm(el) {
  const ings = await API.all('/api/v1/ingredients/');
  const ingItems = ings.map((i) => [i.id, i.canonical_name]);
  el.innerHTML = `${pageHeader('New meal', 'Quantities are required: limits per meal cannot be checked without them.')}
    <form id="mf" class="card card-pad space-y-4 max-w-3xl">
      <div class="grid md:grid-cols-2 gap-3">${field('name', 'Meal name', { required: true })}${selectField('category', 'Meal time', CATEGORIES.map((c) => [c, label(c)]))}
        ${field('serving_size', 'Serving size', { value: '1 portion' })}${field('cooking_method', 'Cooking method', { placeholder: 'Boiled' })}</div>
      ${selectField('texture', 'Texture', [['', 'Regular'], ['soft', 'Soft'], ['pureed', 'Pureed']])}
      <div><h3 class="mb-2">Ingredients</h3><div id="rows" class="space-y-2"></div><button type="button" class="btn btn-sm mt-2" id="addRow">Add ingredient</button></div>
      <datalist id="ingList">${ingItems.map(([, t]) => `<option value="${esc(t)}"></option>`).join('')}</datalist>
      <div class="flex gap-2"><button class="btn btn-primary">Create meal</button><a href="/meals/" class="btn">Cancel</a></div>
    </form>`;
  const addRow = () => {
    const div = document.createElement('div');
    div.className = 'grid grid-cols-[1fr_110px_90px_auto] gap-2';
    div.innerHTML = `<input list="ingList" placeholder="Ingredient" data-ing><input type="number" step="any" placeholder="Qty" data-qty><select data-unit><option>g</option><option>ml</option><option>piece</option></select><button type="button" class="btn btn-sm btn-ghost">Remove</button>`;
    div.querySelector('button').onclick = () => div.remove();
    $('#rows').appendChild(div);
  };
  addRow(); addRow();
  $('#addRow').onclick = addRow;
  $('#mf').onsubmit = async (e) => {
    e.preventDefault();
    const d = formData(e.target);
    const lines = [];
    for (const r of $$('#rows > div')) {
      const name = $('[data-ing]', r).value.trim(); if (!name) continue;
      const ing = pickId(ingItems, name);
      if (!ing) { toast(`“${name}” is not in the ingredient registry. Register it first.`, 'error'); return; }
      const qty = $('[data-qty]', r).value;
      if (!qty) { toast(`Enter a quantity for ${name}.`, 'error'); return; }
      lines.push({ ingredient: ing, quantity: qty, unit: $('[data-unit]', r).value });
    }
    const res = await act(e.submitter, () => API.post('/api/v1/meals/', { name: d.name, category: d.category, serving_size: d.serving_size, cooking_method: d.cooking_method, ingredients: lines }), 'Meal created');
    if (res) location.href = `/meals/${res.data.id}/`;
  };
}

/* ------------------------------------------------------------- diet plans */
route('plans', async (parts, el) => {
  if (parts[0]) return planDetail(parts[0], el);
  const [plans, pats] = await Promise.all([API.all('/api/v1/diet-plans/'), API.all('/api/v1/patients/')]);
  el.innerHTML = `${pageHeader('Diet plans', 'Plans are built only from meals that are safe for the patient, then signed off by a physician.',
    hasRole('dietitian', 'physician') ? '<button class="btn btn-primary" id="newPlan">New plan</button>' : '')}
    <div class="card">${table(['Plan', 'Patient', 'Dates', 'Version', 'Status'], plans.map((p) => [
      `<a class="font-medium" href="/plans/${p.id}/">${esc(p.title)}</a>`, esc(p.patient_name), `${fmtDate(p.start_date)} – ${fmtDate(p.end_date)}`, `v${p.current_version_number}`, badge(p.status)]), 'No plans yet.')}</div>`;
  const openNew = (pid) => modal('New diet plan', `
      ${selectField('patient', 'Patient', pats.map((p) => [p.id, p.full_name]), { value: pid || '', required: true })}
      ${field('title', 'Title', { required: true, placeholder: '3-day low-sodium plan' })}
      <div class="grid grid-cols-2 gap-3">${field('start_date', 'Start', { type: 'date', value: today(), required: true })}${field('end_date', 'End', { type: 'date', value: today(), required: true })}</div>
      ${textArea('dietitian_notes', 'Notes for the physician')}`, {
    submitText: 'Create and generate',
    onSubmit: async (d) => {
      const r = await API.post('/api/v1/diet-plans/', { ...d, plan_type: d.start_date === d.end_date ? 'daily' : 'weekly' });
      try { await API.post(`/api/v1/diet-plans/${r.data.id}/generate/`, {}); } catch (e) { toast(e.message, 'error'); }
      location.href = `/plans/${r.data.id}/`;
    },
  });
  if ($('#newPlan')) $('#newPlan').onclick = () => openNew();
  if (qs('new') && hasRole('dietitian', 'physician')) openNew(qs('new'));
});

route('approvals', async (_, el) => {
  const plans = (await API.all('/api/v1/diet-plans/')).filter((p) => ['SUBMITTED_FOR_DOCTOR', 'DOCTOR_REVIEW'].includes(p.status));
  el.innerHTML = `${pageHeader('Plan approvals', 'Plans sent by dietitians. Approving re-checks every meal against the patient’s record as it is now.')}
    <div class="card">${table(['Plan', 'Patient', 'Dates', 'Sent'], plans.map((p) => [`<a class="font-medium" href="/plans/${p.id}/">${esc(p.title)}</a>`, esc(p.patient_name), `${fmtDate(p.start_date)} – ${fmtDate(p.end_date)}`, fmtTime(p.updated_at)]), 'No plans are waiting for you.')}</div>`;
});

async function planDetail(id, el) {
  const p = (await API.get(`/api/v1/diet-plans/${id}/`)).data;
  const A = p.actions || {};
  const gen = p.generation || {};
  const warnCount = p.days.reduce((n, d) => n + d.slots.filter((s) => s.classification === 'WARNING').length, 0);
  const SLOT_ORDER = ['breakfast', 'morning_snack', 'lunch', 'afternoon_snack', 'dinner', 'night_snack'];
  const goalCell = (code, val) => {
    const g = (p.goals || []).find((x) => x.code === code) || {};
    const bad = val !== null && val !== undefined && ((g.min !== null && g.min !== undefined && val < g.min) || (g.max !== null && g.max !== undefined && val > g.max));
    return `<span class="${bad ? 'text-red-700 font-medium' : ''}">${fmtNum(val)}</span>`;
  };
  el.innerHTML = `
    ${pageHeader(p.title, `<a href="/patients/${p.patient.id}/">${esc(p.patient.name)}</a> · ${fmtDate(p.start_date)} – ${fmtDate(p.end_date)} · version ${p.current_version_number}`,
      `${A.generate ? '<button class="btn" id="genBtn">Generate again</button>' : ''}
       ${A.submit ? '<button class="btn btn-primary" id="submitBtn">Send to physician</button>' : ''}
       ${A.reject ? '<button class="btn btn-danger" id="rejectBtn">Return or reject</button>' : ''}
       ${A.approve ? '<button class="btn btn-primary" id="approveBtn">Approve plan</button>' : ''}
       ${A.suspend ? '<button class="btn btn-danger" id="suspendBtn">Suspend</button>' : ''}
       ${A.resume ? '<button class="btn" id="resumeBtn">Resume</button>' : ''}
       ${p.status === 'ACTIVE' && hasRole('kitchen', 'physician', 'admin') ? '<button class="btn" id="ordersBtn">Send today’s meals to kitchen</button>' : ''}`)}
    <div class="flex flex-wrap items-center gap-2 mb-4 text-sm">${badge(p.status)}
      ${p.stale ? '<span class="tag tag-amber">Patient record changed since this plan was made. Check again.</span>' : ''}
      ${warnCount ? `<span class="tag tag-amber">${warnCount} meal(s) need clinical review</span>` : ''}
      <span class="muted">Allergy profile: ${esc(label(p.patient.allergy_profile_state))}</span>
      <button class="btn btn-sm" id="reverifyBtn">Re-check all meals</button></div>
    ${gen.status && !['OPTIMAL', 'FEASIBLE'].includes(gen.status) ? `<div class="card card-pad mb-4 border-amber-300 bg-amber-50"><h3>No plan could meet every limit</h3><ul class="list-disc ml-5 text-sm mt-1">${(gen.explanation || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>` : ''}
    <div class="grid lg:grid-cols-3 gap-4">
      <div class="lg:col-span-2 space-y-4">
        ${p.days.map((d) => `
          <div class="card">
            <div class="card-head"><h2>${fmtDate(d.date)}</h2><div class="text-xs muted">${(p.goals || []).map((g) => `${label(g.code)}: ${goalCell(g.code, (d.totals || {})[g.code])}${g.min || g.max ? ` <span class="muted">(${g.min ? fmtNum(g.min) : '…'}–${g.max ? fmtNum(g.max) : '…'})</span>` : ''}`).join(' · ')}</div></div>
            ${table(['Meal time', 'Meal', 'Portion', 'Check', ''], d.slots.slice().sort((a, b) => SLOT_ORDER.indexOf(a.slot) - SLOT_ORDER.indexOf(b.slot)).map((s) => [
              esc(label(s.slot)), `<span class="font-medium">${esc(s.meal)}</span>`, `×${fmtNum(s.portion, 2)}`,
              s.run_id ? `<a href="/check/?run=${s.run_id}">${verdictTag(s.classification)}</a>` : verdictTag(s.classification),
              A.edit ? `<button class="btn btn-sm" data-replace="${s.id}" data-slot="${s.slot}">Replace</button>` : ''])) }
          </div>`).join('') || '<div class="card empty">This plan has no meals yet. Generate it.</div>'}
      </div>
      <div class="space-y-4">
        <div class="card card-pad">
          <h2>How it was built</h2>
          <dl class="kv mt-2"><dt>Solver</dt><dd>${esc(gen.solver || '—')} ${gen.status ? `(${esc(gen.status)})` : ''}</dd>
            <dt>Meals considered</dt><dd>${fmtNum((gen.diagnostics || {}).considered)}</dd><dt>Eligible</dt><dd>${fmtNum((gen.diagnostics || {}).eligible)}</dd></dl>
          <ul class="list-disc ml-5 mt-2 text-xs muted space-y-1">${(gen.explanation || []).map((x) => `<li>${esc(x)}</li>`).join('')}${(gen.goal_notes || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
          <p class="text-xs muted mt-2">Unsafe meals are never offered to the solver. Limits are hard rules; only nutritional fit and preferences are optimised.</p>
        </div>
        <div class="card card-pad"><h2>Dietitian notes</h2><p class="text-sm mt-1">${esc(p.dietitian_notes || '—')}</p></div>
        <div class="card"><div class="card-head"><h2>Decisions and history</h2></div>
          <ul class="card-pad space-y-2 text-xs">
            ${(p.approvals || []).map((a) => `<li><span class="font-medium">${esc(label(a.decision))}</span> by ${esc(a.by)} (v${a.plan_version}) · ${fmtTime(a.at)}<br>${esc(a.notes)}</li>`).join('')}
            ${(p.revisions || []).map((r) => `<li>${esc(r.summary)} <span class="muted">· ${fmtTime(r.at)}</span></li>`).join('')}
          </ul></div>
      </div>
    </div>`;
  const reload = () => planDetail(id, el);
  const go = (btn, fn, msg) => act(btn, async () => { await fn(); reload(); }, msg);
  if ($('#genBtn')) $('#genBtn').onclick = () => modal('Generate plan', `
      <p class="text-sm">The planner checks every available meal for this patient, keeps only safe ones and picks the combination closest to the targets.</p>
      <label class="text-sm font-normal text-slate-700"><input type="checkbox" name="allow_warning"> Also allow Warning meals (they will need review)</label>`, {
    submitText: 'Generate', onSubmit: async (d) => { await API.post(`/api/v1/diet-plans/${id}/generate/`, { allow_warning: d.allow_warning }); toast('Plan generated'); reload(); },
  });
  if ($('#submitBtn')) $('#submitBtn').onclick = () => modal('Send to physician', textArea('notes', 'Notes for the physician', { value: p.dietitian_notes }), {
    submitText: 'Send', onSubmit: async (d) => { await API.post(`/api/v1/diet-plans/${id}/submit/`, d); toast('Sent for approval'); reload(); },
  });
  if ($('#approveBtn')) $('#approveBtn').onclick = () => modal('Approve plan', `${textArea('notes', 'Approval note')}
      ${warnCount ? '<label class="text-sm font-normal text-slate-700"><input type="checkbox" name="acknowledge_warnings"> I have reviewed the Warning meals in this plan</label>' : ''}
      <p class="text-xs muted">Every meal is re-checked now. Approval is blocked if any meal has become unsafe.</p>`, {
    submitText: 'Approve', onSubmit: async (d) => { await API.post(`/api/v1/diet-plans/${id}/approve/`, d); toast('Plan approved and active'); reload(); },
  });
  if ($('#rejectBtn')) $('#rejectBtn').onclick = () => modal('Return or reject', `${selectField('decision', 'Decision', [['modification_required', 'Ask for changes'], ['rejected', 'Reject']])}${textArea('notes', 'Reason (required)', { required: true })}`, {
    danger: true, submitText: 'Confirm', onSubmit: async (d) => { await API.post(`/api/v1/diet-plans/${id}/reject/`, d); toast('Decision saved'); reload(); },
  });
  if ($('#suspendBtn')) $('#suspendBtn').onclick = () => modal('Suspend plan', textArea('reason', 'Reason', { required: true }), {
    danger: true, submitText: 'Suspend', onSubmit: async (d) => { await API.post(`/api/v1/diet-plans/${id}/suspend/`, d); toast('Plan suspended'); reload(); },
  });
  if ($('#resumeBtn')) $('#resumeBtn').onclick = (e) => go(e.target, () => API.post(`/api/v1/diet-plans/${id}/resume/`, { reason: 'resumed' }), 'Plan resumed');
  $('#reverifyBtn').onclick = async (e) => {
    const r = await act(e.target, () => API.post(`/api/v1/diet-plans/${id}/reverify/`));
    if (r) { const d = r.data || {}; const c = {}; (d.meals || []).forEach((m) => { c[m.classification] = (c[m.classification] || 0) + 1; }); toast(`Re-checked ${(d.meals || []).length} meals: ${Object.entries(c).map(([k, v]) => `${v} ${k}`).join(', ')}`); reload(); }
  };
  if ($('#ordersBtn')) $('#ordersBtn').onclick = (e) => act(e.target, async () => {
    const r = await API.post('/api/v1/meal-orders/from-plan/', { plan_id: id, date: today() });
    toast(`${r.data.created} order(s) sent to the kitchen`);
  });
  $$('[data-replace]').forEach((b) => b.onclick = async () => {
    const meals = (await API.all('/api/v1/meals/')).filter((m) => m.category === b.dataset.slot && m.is_active);
    modal('Replace meal', `${selectField('meal_id', 'New meal', meals.map((m) => [m.id, m.name]), { required: true })}${textArea('notes', 'Note (required if the meal has a Warning)')}
      <p class="text-xs muted">The new meal is checked for this patient before it is added. Unsafe meals are refused.</p>`, {
      onSubmit: async (d) => { await API.post(`/api/v1/diet-plans/${id}/meals/${b.dataset.replace}/replace/`, d); toast('Meal replaced'); reload(); },
    });
  });
}

/* ------------------------------------------------------------------ kitchen */
const ORDER_FLOW = ['ORDERED', 'SAFETY_RECHECK', 'CLEARED_FOR_PREPARATION', 'PREPARING', 'PREPARATION_COMPLETED', 'FINAL_VERIFICATION', 'READY_FOR_DELIVERY', 'DELIVERED'];
const NEXT_LABEL = {
  SAFETY_RECHECK: 'Run safety recheck', PREPARING: 'Start cooking', PREPARATION_COMPLETED: 'Mark cooked', FINAL_VERIFICATION: 'Final check', READY_FOR_DELIVERY: 'Final check',
  DELIVERED: 'Delivered', CANCELLED: 'Cancel', CONSUMED: 'Eaten', PARTIALLY_CONSUMED: 'Partly eaten', REJECTED: 'Refused', CLEARED_FOR_PREPARATION: 'Clear',
};
route('kitchen', async (_, el) => {
  const day = qs('date') || today();
  const [orders, plans] = await Promise.all([API.all(`/api/v1/meal-orders/?service_date=${day}`), API.all('/api/v1/diet-plans/?status=ACTIVE')]);
  const done = ['CONSUMED', 'PARTIALLY_CONSUMED', 'REJECTED', 'CANCELLED'];
  el.innerHTML = `${pageHeader('Kitchen orders', `Meals ordered for ${fmtDate(day)}. Each meal is checked again before cooking and before it leaves the kitchen.`,
    `<input type="date" id="day" value="${day}" class="w-auto">${hasRole('kitchen', 'physician', 'admin') && plans.length ? '<button class="btn btn-primary" id="fromPlan">Load orders from active plans</button>' : ''}`)}
    <div class="grid md:grid-cols-4 gap-3 mb-4">
      ${[['To check', ['ORDERED', 'SAFETY_RECHECK']], ['Cooking', ['CLEARED_FOR_PREPARATION', 'PREPARING', 'PREPARATION_COMPLETED', 'FINAL_VERIFICATION']], ['Ready / delivered', ['READY_FOR_DELIVERY', 'DELIVERED']], ['Escalated', ['ESCALATED']]]
        .map(([t, st]) => `<div class="stat"><div class="stat-num">${orders.filter((o) => st.includes(o.status)).length}</div><div class="stat-label">${t}</div></div>`).join('')}
    </div>
    <div class="card">${table(['Patient', 'Meal', 'Status', 'Next step'], orders.filter((o) => !done.includes(o.status) || qs('all')).map((o) => [
      `<span class="font-medium">${esc(o.patient_name)}</span><div class="text-xs muted">${esc(o.ward)} · bed ${esc(o.bed)}</div>`,
      `${esc(o.meal_name)}<div class="text-xs muted">${esc(label(o.category))} · recipe v${o.verified_recipe_version}</div>`,
      `${badge(o.status)}${o.clearance_note ? `<div class="text-xs muted mt-1">Cleared: ${esc(o.clearance_note)}</div>` : ''}`,
      `<div class="flex flex-wrap gap-1">${(o.next_states || []).filter((s) => !['CONSUMED', 'PARTIALLY_CONSUMED', 'REJECTED'].includes(s) && !(s === 'SAFETY_RECHECK' && ['PREPARING', 'CLEARED_FOR_PREPARATION'].includes(o.status))).map((s) =>
        `<button class="btn btn-sm ${s === 'CANCELLED' ? 'btn-ghost' : ''} ${['SAFETY_RECHECK', 'PREPARING', 'PREPARATION_COMPLETED', 'FINAL_VERIFICATION', 'READY_FOR_DELIVERY', 'DELIVERED'].includes(s) && s !== 'CANCELLED' ? 'btn-primary' : ''}" data-order="${o.id}" data-to="${s}">${esc(o.status === 'ESCALATED' && s === 'SAFETY_RECHECK' ? 'Check again' : (NEXT_LABEL[s] || label(s)))}</button>`).join('')}
        ${['PREPARING', 'CLEARED_FOR_PREPARATION'].includes(o.status) ? `<button class="btn btn-sm" data-sub="${o.id}" data-meal="${o.meal}">Substitute ingredient</button>` : ''}</div>`]),
      'No open orders for this day.')}
      <p class="px-5 py-3 text-xs muted border-t border-slate-100">Escalated means the recheck found a problem or the recipe changed. A clinician must review it; the kitchen cannot override it. ${qs('all') ? '' : `<a href="?date=${day}&all=1">Show finished orders</a>`}</p></div>`;
  $('#day').onchange = (e) => { location.href = `/kitchen/?date=${e.target.value}`; };
  const reload = () => ROUTES.kitchen([], el);
  if ($('#fromPlan')) $('#fromPlan').onclick = (e) => act(e.target, async () => {
    let n = 0;
    for (const p of plans) n += (await API.post('/api/v1/meal-orders/from-plan/', { plan_id: p.id, date: day })).data.created;
    toast(`${n} new order(s) loaded`); reload();
  });
  $$('[data-order]').forEach((b) => b.onclick = async () => {
    const to = b.dataset.to;
    if (to === 'CANCELLED') {
      return modal('Cancel order', textArea('reason', 'Reason', { required: true }), { danger: true, submitText: 'Cancel order', onSubmit: async (d) => { await API.post(`/api/v1/meal-orders/${b.dataset.order}/transition/`, { status: to, reason: d.reason }); reload(); } });
    }
    const r = await act(b, () => API.post(`/api/v1/meal-orders/${b.dataset.order}/transition/`, { status: to }));
    if (r) { toast(r.data.status === 'ESCALATED' ? 'Escalated: the check did not clear this meal' : `Now: ${label(r.data.status)}`, r.data.status === 'ESCALATED' ? 'error' : 'ok'); reload(); }
  });
  $$('[data-sub]').forEach((b) => b.onclick = async () => {
    const [meal, ings] = await Promise.all([API.get(`/api/v1/meals/${b.dataset.meal}/`).then((r) => r.data), API.all('/api/v1/ingredients/')]);
    const items = ings.map((i) => [i.id, i.canonical_name]);
    modal('Substitute an ingredient', `
      ${selectField('original_ingredient', 'Ingredient being replaced', ((meal.current_version || {}).ingredients || []).map((i) => [i.ingredient, i.ingredient_name]))}
      ${pickerHtml('substitute', 'Replace with', items, { required: true })}${textArea('reason', 'Reason', { required: true })}
      <p class="text-xs muted">Any substitution sends the order back to the safety recheck.</p>`, {
      onSubmit: async (d) => {
        const sub = pickId(items, d.substitute_label);
        if (!sub) throw new Error('Pick the substitute from the list.');
        const r = await API.post(`/api/v1/meal-orders/${b.dataset.sub}/substitutions/`, { original_ingredient: d.original_ingredient, substitute_ingredient: sub, reason: d.reason });
        toast(r.data.message || r.data.headline || 'Substitution recorded; order sent back to recheck'); reload();
      },
    });
  });
});

/* -------------------------------------------------------------------- ward */
let intakeChart;
route('ward', async (_, el) => {
  const pats = await API.all('/api/v1/patients/');
  const pid = qs('patient') || ((pats.find((p) => p.allergy_profile_state === 'VERIFIED') || pats[0] || {}).id);
  const day = qs('date') || today();
  const [daily, weekly, delivered, meals] = await Promise.all([
    API.get(`/api/v1/tracking/patients/${pid}/daily/?date=${day}`).then((r) => r.data),
    API.get(`/api/v1/tracking/patients/${pid}/weekly/?end=${day}`).then((r) => r.data),
    API.all(`/api/v1/meal-orders/?patient=${pid}&status=DELIVERED`),
    API.all('/api/v1/meals/'),
  ]);
  const stateTone = { over: 'UNSAFE', under: 'WARNING', within: 'SAFE', not_reached_yet: 'info', no_data: 'gray', incomplete: 'WARNING', no_limit: 'info' };
  el.innerHTML = `${pageHeader('Ward and intake', 'Record what was actually eaten. Intake is calculated from the share of each meal eaten, not from the plan.',
    `<select id="pat" class="w-auto">${pats.map((p) => `<option value="${p.id}" ${p.id === pid ? 'selected' : ''}>${esc(p.full_name)} · ${esc(p.ward)} ${esc(p.bed_number)}</option>`).join('')}</select><input type="date" id="day" value="${day}" class="w-auto">
     ${hasRole('nurse', 'dietitian', 'physician', 'admin') ? '<button class="btn btn-primary" id="recordBtn">Record a meal</button>' : ''}`)}
    ${delivered.length ? `<div class="card mb-4"><div class="card-head"><h2>Delivered, waiting for intake</h2></div>${table(['Meal', 'Delivered', ''], delivered.map((o) => [esc(o.meal_name), fmtTime(o.updated_at), `<button class="btn btn-sm btn-primary" data-rec-order="${o.id}" data-meal="${o.meal}">Record intake</button>`]))}</div>` : ''}
    <div class="grid lg:grid-cols-3 gap-4">
      <div class="lg:col-span-2 space-y-4">
        <div class="card"><div class="card-head"><h2>${fmtDate(daily.date)}: intake against targets</h2><span class="text-xs muted">${daily.meals_recorded} meal(s) recorded</span></div>
          ${table(['Nutrient', 'Eaten', 'Target', 'Allowed range', 'Result'], (daily.targets || []).map((t) => [
            esc(label(t.nutrient_code)), t.actual !== null ? `${fmtNum(t.actual)} ${esc(t.unit)}` : (t.lower_bound !== null ? `at least ${fmtNum(t.lower_bound)} ${esc(t.unit)}` : '—'),
            fmtNum(t.target), `${t.min !== null ? fmtNum(t.min) : '…'} – ${t.max !== null ? fmtNum(t.max) : '…'}`, badge(stateTone[t.state] || 'gray', label(t.state))]), 'No targets set for this patient.')}
          <p class="px-5 py-3 text-xs muted border-t border-slate-100">“Incomplete” means at least one eaten meal has missing nutrient data, so only a lower bound is known. A shortfall is judged only after the day ends.</p></div>
        <div class="card card-pad"><h2 class="mb-3">Energy over the last 7 days</h2><div class="h-56"><canvas id="weekChart"></canvas></div></div>
      </div>
      <div class="card"><div class="card-head"><h2>Recorded meals</h2></div>
        <ul class="divide-y divide-slate-100">${(daily.records || []).map((r) => `<li class="px-5 py-3 text-sm"><div class="flex justify-between gap-2"><span class="font-medium">${esc(r.meal_name || r.meal)}</span>${badge(r.status === 'consumed' ? 'SAFE' : 'WARNING', `${fmtNum(r.consumption_percentage)}% eaten`)}</div>
          <div class="text-xs muted">${fmtTime(r.recorded_at)}${r.reported_symptoms ? ` · <span class="text-red-700">Symptoms: ${esc(r.reported_symptoms)}</span>` : ''}</div></li>`).join('') || '<li class="empty">Nothing recorded for this day.</li>'}</ul></div>
    </div>`;
  const nav = (p, d) => { location.href = `/ward/?patient=${p}&date=${d}`; };
  $('#pat').onchange = (e) => nav(e.target.value, day);
  $('#day').onchange = (e) => nav(pid, e.target.value);
  const energyTarget = ((weekly.days[0] || {}).targets || []).find((t) => t.nutrient_code === 'energy_kcal') || {};
  if (window.Chart) {
    if (intakeChart) intakeChart.destroy();
    intakeChart = new Chart($('#weekChart'), {
      type: 'bar',
      data: {
        labels: weekly.days.map((d) => new Date(d.date).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric' })),
        datasets: [{ label: 'Energy eaten (kcal)', data: weekly.days.map((d) => { const t = (d.targets || []).find((x) => x.nutrient_code === 'energy_kcal'); return t ? (t.actual ?? t.lower_bound) : ((d.nutrients || {}).energy_kcal || {}).value ?? null; }), backgroundColor: '#2a8a8a', borderRadius: 3 }],
      },
      options: {
        maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { footer: () => energyTarget.min ? `Range ${energyTarget.min}–${energyTarget.max} kcal` : '' } } },
        scales: { y: { beginAtZero: true, suggestedMax: energyTarget.max || undefined, grid: { color: '#eef2f6' } }, x: { grid: { display: false } } },
      },
    });
  }
  const recordModal = (orderId, mealId) => modal('Record a meal', `
      ${orderId ? '' : selectField('meal_id', 'Meal', meals.map((m) => [m.id, `${m.name} · ${label(m.category)}`]), { required: true })}
      <div class="grid grid-cols-2 gap-3">${selectField('status', 'What happened', [['consumed', 'Ate all'], ['partial', 'Ate part'], ['rejected', 'Refused'], ['skipped', 'Skipped']])}
      ${field('consumption_percentage', 'Share eaten (%)', { type: 'number', value: '100' })}</div>
      ${textArea('reported_symptoms', 'Symptoms after eating (leave empty if none)', { placeholder: 'e.g. itching, lip swelling, vomiting' })}
      ${textArea('comments', 'Comments')}
      <p class="text-xs muted">Any symptom creates an adverse-reaction report and a critical alert for the clinical team. No substitute meal is suggested automatically.</p>`, {
    submitText: 'Save',
    onSubmit: async (d) => {
      const body = { patient_id: pid, meal_id: mealId || d.meal_id, status: d.status, consumption_percentage: d.consumption_percentage, reported_symptoms: d.reported_symptoms, comments: d.comments };
      if (orderId) body.meal_order = orderId;
      const r = await API.post('/api/v1/tracking/consumption/', body);
      toast(r.data.escalated ? 'Saved. Possible reaction escalated to the clinical team.' : 'Intake saved', r.data.escalated ? 'error' : 'ok');
      ROUTES.ward([], el);
    },
  });
  if ($('#recordBtn')) $('#recordBtn').onclick = () => recordModal();
  $$('[data-rec-order]').forEach((b) => b.onclick = () => recordModal(b.dataset.recOrder, b.dataset.meal));
});

/* ------------------------------------------------------------------ alerts */
route('alerts', async (_, el) => {
  const [alerts, reactions] = await Promise.all([API.all('/api/v1/alerts/'), API.get('/api/v1/adverse-reactions/').then((r) => r.data)]);
  el.innerHTML = `${pageHeader('Alerts', 'Intake outside the prescribed range, repeated low intake and reported reactions.')}
    <div class="card mb-4">${table(['Patient', 'Alert', 'Severity', 'Raised', ''], alerts.map((a) => [
      `<a href="/patients/${a.patient}/">${esc(a.patient_name)}</a>`, `<div class="font-medium">${esc(label(a.alert_type))}</div><div class="text-xs">${esc(a.message)}</div>`, badge(a.severity), fmtTime(a.created_at),
      a.is_acknowledged ? `<span class="text-xs muted">Seen by ${esc(a.acknowledged_by_name)}</span>` : `<button class="btn btn-sm" data-ack="${a.id}">Acknowledge</button>`]), 'No alerts.')}</div>
    <div class="card"><div class="card-head"><h2>Adverse reaction reports</h2></div>${table(['Patient', 'Meal', 'What was reported', 'Reported by', 'When'], reactions.map((r) => [
      `<a href="/patients/${r.patient_id}/">${esc(r.patient)}</a>`, esc(r.meal), esc(r.description), esc(r.reported_by), fmtTime(r.created_at)]), 'No reactions reported.')}</div>`;
  $$('[data-ack]').forEach((b) => b.onclick = () => modal('Acknowledge alert', textArea('note', 'What was done'), {
    submitText: 'Acknowledge', onSubmit: async (d) => { await API.post(`/api/v1/alerts/${b.dataset.ack}/acknowledge/`, d); toast('Alert acknowledged'); ROUTES.alerts([], el); refreshAlertCount(); },
  }));
});

/* ------------------------------------------------------------ ingredients */
route('knowledge', async (parts, el) => {
  const tab = qs('tab') || 'registry';
  const canEdit = hasRole('admin', 'physician', 'dietitian');
  el.innerHTML = `${pageHeader('Ingredients', 'The ingredient registry and its links are the knowledge the checks run on. Only clinically validated links can make a meal Unsafe.')}
    ${tabs('ktabs', [['registry', 'Registry'], ['links', 'Links between ingredients'], ['matcher', 'Name matcher']], tab)}<div id="kbody"></div>`;
  bindTabs('ktabs', (t) => { history.replaceState(null, '', `?tab=${t}`); draw(t); });
  const ings = await API.all('/api/v1/ingredients/');
  const items = ings.map((i) => [i.id, i.canonical_name]);
  async function draw(t) {
    const body = $('#kbody');
    if (t === 'registry') {
      body.innerHTML = `<div class="card"><div class="p-3 border-b border-slate-100 flex gap-2"><input id="iq" placeholder="Search name or synonym">${canEdit ? '<button class="btn btn-primary whitespace-nowrap" id="addIng">Register ingredient</button>' : ''}</div><div id="ilist"></div></div>`;
      const show = (q = '') => {
        const rows = ings.filter((i) => !q || (i.canonical_name + ' ' + (i.synonyms || []).map((s) => s.synonym).join(' ')).toLowerCase().includes(q.toLowerCase()));
        $('#ilist').innerHTML = table(['Ingredient', 'Category', 'Synonyms', 'Allergen information', 'Record'], rows.map((i) => [
          `<span class="font-medium">${esc(i.canonical_name)}</span>${i.parent_name ? `<div class="text-xs muted">type of ${esc(i.parent_name)}</div>` : ''}`, esc(i.category),
          `<span class="text-xs">${esc((i.synonyms || []).map((s) => s.synonym + (s.language && s.language !== 'en' ? ` (${s.language})` : '')).join(', '))}</span>`,
          badge(i.allergen_info_status === 'unknown' ? 'WARNING' : 'info', label(i.allergen_info_status)), badge(i.verification_status === 'verified' ? 'SAFE' : 'WARNING', label(i.verification_status))]), 'No ingredients match.');
      };
      show();
      $('#iq').oninput = (e) => show(e.target.value);
      if ($('#addIng')) $('#addIng').onclick = () => modal('Register ingredient', `
          ${field('canonical_name', 'Name', { required: true })}${field('category', 'Category', { placeholder: 'food, spice, allergen…' })}
          ${selectField('allergen_info_status', 'Allergen information', [['unknown', 'Unknown'], ['declared', 'Declared'], ['documented_none', 'Documented: none']])}
          <p class="text-xs muted">If a similar name already exists you will be asked to confirm it is really a new ingredient. Similar names never merge automatically.</p>`, {
        onSubmit: async (d, form) => {
          try { await API.post('/api/v1/ingredients/', { ...d, confirm_new: form.dataset.confirm === '1' }); }
          catch (e) {
            if (e.code === 'confirmation_required') { form.dataset.confirm = '1'; throw new Error(`${e.message} Press Save again to register it as a new ingredient.`); }
            throw e;
          }
          toast('Ingredient registered'); location.reload();
        },
      });
    } else if (t === 'links') {
      const rels = await API.all('/api/v1/ingredient-relationships/');
      body.innerHTML = `<div class="card"><div class="card-head"><div><h2>Links</h2><p class="text-xs muted">“Derived from” and “contains” links are followed to find hidden allergens (up to a fixed depth, with cycle protection).</p></div>
        ${canEdit ? '<button class="btn btn-primary" id="addRel">Add link</button>' : ''}</div>
        ${table(['From', 'Link', 'To', 'Validated', 'Source'], rels.map((r) => [esc(r.source_name), `<span class="tag tag-gray">${esc(label(r.relationship_type))}</span>`, esc(r.target_name),
          r.is_clinically_validated ? badge('SAFE', 'Validated') : (hasRole('physician') ? `<button class="btn btn-sm" data-validate="${r.id}">Validate</button>` : badge('WARNING', 'Not validated')), `<span class="text-xs">${esc(r.provenance)}</span>`]), 'No links.')}</div>`;
      if ($('#addRel')) $('#addRel').onclick = () => modal('Add link', `
          ${pickerHtml('source', 'Ingredient', items, { required: true })}
          ${selectField('relationship_type', 'Link', [['derived_from', 'is derived from'], ['contains', 'contains'], ['is_a', 'is a type of'], ['may_contain', 'may contain'], ['shared_equipment', 'shares equipment with'], ['possible_cross_contact', 'possible cross-contact with'], ['synonym_of', 'is another name for']])}
          ${pickerHtml('target', 'Other ingredient', items, { required: true })}${field('provenance', 'Source of this information', { required: true, placeholder: 'Supplier specification sheet, 2026' })}
          ${hasRole('physician') ? '<label class="text-sm font-normal text-slate-700"><input type="checkbox" name="is_clinically_validated"> I validate this link clinically</label>' : '<p class="text-xs muted">A physician must validate the link before it can make a meal Unsafe. Until then it only causes a Warning.</p>'}`, {
        onSubmit: async (d) => {
          const s = pickId(items, d.source_label), tg = pickId(items, d.target_label);
          if (!s || !tg) throw new Error('Pick both ingredients from the list.');
          await API.post('/api/v1/ingredient-relationships/', { source_ingredient: s, target_ingredient: tg, relationship_type: d.relationship_type, provenance: d.provenance,
            is_clinically_validated: !!d.is_clinically_validated, creates_definitive_allergy_conflict: !!d.is_clinically_validated });
          toast('Link saved'); draw('links');
        },
      });
      $$('[data-validate]').forEach((b) => b.onclick = () => act(b, async () => { await API.patch(`/api/v1/ingredient-relationships/${b.dataset.validate}/`, { is_clinically_validated: true, creates_definitive_allergy_conflict: true }); draw('links'); }, 'Link validated'));
    } else {
      body.innerHTML = `<div class="card card-pad max-w-3xl"><h2>Name matcher</h2><p class="text-sm muted mt-1">Type an ingredient as written on a recipe or label. Exact names and registered synonyms resolve on their own. Similar-looking names are only suggestions and need a person to confirm them.</p>
        <form id="nf" class="flex gap-2 mt-3"><input name="text" placeholder="e.g. doodh, groundnut, coconut milk, butternut squash" required><button class="btn btn-primary">Match</button></form><div id="nres" class="mt-4"></div></div>`;
      $('#nf').onsubmit = async (e) => {
        e.preventDefault();
        const r = await act(e.submitter, () => API.post('/api/v1/ingredients/normalize/', { name: formData(e.target).text }));
        if (!r) return;
        const m = r.data;
        const auto = !!m.matched_ingredient_id && !m.review_required;
        const head = auto ? `Resolved to “${esc(m.matched_canonical_name)}”` : m.matching_method === 'no_match' ? 'Not in the registry' : 'Needs a person to confirm';
        const why = auto ? `Matched by ${esc(label(m.matching_method))}. Exact names and registered synonyms are trusted.`
          : m.matching_method === 'no_match' ? 'Nothing similar was found. Register it as a new ingredient; until then any meal using it gets a Warning.'
          : 'Only similar names were found. Similar names are suggestions, never matches: a meal using this text gets a Warning until someone confirms the right ingredient.';
        $('#nres').innerHTML = `<div class="verdict ${auto ? 'verdict-SAFE' : 'verdict-WARNING'}"><div class="font-semibold">${head}</div><div class="text-sm mt-1">${why}</div>
          <div class="text-xs mt-1">Cleaned input: “${esc(m.normalized_input)}”</div></div>
          ${(m.candidates || []).length && !auto ? `<h3 class="mt-4 mb-2">Suggestions (not matches)</h3>${table(['Ingredient', 'How it was found', 'Similarity', 'Risk note'], m.candidates.map((c) => [esc(c.name), esc(label(c.method || '')), `${fmtNum(c.score)}%`, `<span class="text-xs ${c.warning ? 'text-red-700' : ''}">${esc(c.warning || '')}</span>`]))}` : ''}`;
      };
    }
  }
  draw(tab);
});

/* ------------------------------------------------------------------ rules */
route('rules', async (_, el) => {
  const [diets, mcr, meals] = await Promise.all([API.all('/api/v1/therapeutic-diets/'), API.all('/api/v1/medical-condition-rules/'), API.all('/api/v1/meals/')]);
  const exprText = (e) => {
    if (typeof e === 'string') return e;
    if (!e || typeof e !== 'object') return JSON.stringify(e);
    if (e.var) return ({ reachable_names: 'ingredients incl. hidden components', ingredient_names: 'ingredients', texture: 'texture' })[e.var] || label(e.var.replace('nutrients.', '').replace('.value', ''));
    const ops = { LTE: '≤', LT: '<', GTE: '≥', GT: '>', EQ: '=', NEQ: '≠' };
    const a = (e.args || []).map(exprText);
    if (ops[e.op]) return `${a[0]} ${ops[e.op]} ${a[1]}`;
    if (e.op === 'NOT_IN') return `${a[0]} not in ${a[1]}`;
    if (e.op === 'IN') return `${a[0]} in ${a[1]}`;
    if (['AND', 'OR'].includes(e.op)) return a.map((x) => `(${x})`).join(` ${e.op.toLowerCase()} `);
    if (e.op === 'NOT') return `not (${a[0]})`;
    if (e.op === 'BETWEEN') return `${a[0]} between ${a[1]} and ${a[2]}`;
    return JSON.stringify(e);
  };
  el.innerHTML = `${pageHeader('Diets and rules', 'Rules are stored in the database and versioned. The engine evaluates them with three outcomes: pass, fail, or unknown when data are missing. Unknown never passes.')}
    <div class="grid lg:grid-cols-2 gap-4">
      ${diets.map((d) => `<div class="card"><div class="card-head"><div><h2>${esc(d.name)}</h2><p class="text-xs muted">${esc(d.description || '')}</p></div><span class="tag tag-gray">${esc(d.code)}</span></div>
        ${table(['Rule', 'Applies to', 'If broken', ''], (d.constraints || []).map((c) => [esc(c.name), esc(label(c.scope)), badge(c.severity === 'critical' ? 'UNSAFE' : 'WARNING', c.severity === 'critical' ? 'Unsafe' : 'Warning'), `<code class="text-xs">${esc(exprText(c.expression))}</code>`]), 'No rules.')}</div>`).join('')}
      <div class="card"><div class="card-head"><h2>Medical-condition rules</h2></div>
        ${table(['Condition', 'Rule', 'If broken'], mcr.map((r) => [`${esc(r.condition_name)} <span class="muted text-xs">${esc(r.condition_code)}</span>`, `<code class="text-xs">${esc(exprText(r.expression))}</code>`, badge(r.severity === 'critical' ? 'UNSAFE' : 'WARNING', label(r.severity))]), 'No rules.')}</div>
      <div class="card card-pad"><h2>Try a rule on a meal</h2><p class="text-xs muted mt-1">See how the engine evaluates a diet rule against one meal’s computed values.</p>
        <form id="rt" class="space-y-3 mt-3">
          ${selectField('constraint', 'Rule', diets.flatMap((d) => (d.constraints || []).map((c) => [c.id, `${d.name}: ${c.name}`])).concat(mcr.map((r) => [`m:${r.id}`, `${r.condition_name} rule`])))}
          ${selectField('meal_id', 'Meal', meals.map((m) => [m.id, m.name]))}<button class="btn btn-primary">Evaluate</button></form><div id="rtres" class="mt-3"></div></div>
    </div>`;
  $('#rt').onsubmit = async (e) => {
    e.preventDefault();
    const d = formData(e.target);
    const all = diets.flatMap((x) => x.constraints || []).concat(mcr.map((r) => ({ ...r, id: `m:${r.id}` })));
    const c = all.find((x) => x.id === d.constraint);
    const r = await act(e.submitter, () => API.post('/api/v1/rules/test/', { expression: c.expression, meal_id: d.meal_id }));
    if (!r) return;
    const res = r.data.result;
    $('#rtres').innerHTML = `<div class="verdict ${res === 'TRUE' ? 'verdict-SAFE' : res === 'FALSE' ? 'verdict-UNSAFE' : 'verdict-WARNING'}"><div class="font-semibold">${res === 'TRUE' ? 'Pass' : res === 'FALSE' ? 'Fail' : 'Unknown: data missing'}</div>
      <div class="text-sm">${esc(r.data.meaning || '')}</div><code class="text-xs block mt-1">${esc((r.data.trace || []).join('; '))}</code></div>`;
  };
});

/* ---------------------------------------------------------------- reports */
const charts = {};
route('reports', async (_, el) => {
  const tab = qs('tab') || 'summary';
  el.innerHTML = `${pageHeader('Reports and audit', 'How meals are being classified, and who changed what.')}${tabs('rtabs', [['summary', 'Summary'], ['audit', 'Audit log'], ['transitions', 'State changes']], tab)}<div id="rbody"></div>`;
  bindTabs('rtabs', (t) => { history.replaceState(null, '', `?tab=${t}`); draw(t); });
  async function draw(t) {
    const body = $('#rbody');
    if (t === 'summary') {
      const s = (await API.get('/api/v1/reports/summary/?days=30')).data;
      body.innerHTML = `<div class="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
          <div class="stat"><div class="stat-num">${fmtNum(s.runs)}</div><div class="stat-label">Meal checks (30 days)</div></div>
          <div class="stat"><div class="stat-num">${fmtNum(s.warning_rate, 1)}%</div><div class="stat-label">Warning rate</div></div>
          <div class="stat"><div class="stat-num">${fmtNum(s.unsafe_rate, 1)}%</div><div class="stat-label">Unsafe rate</div></div>
          <div class="stat"><div class="stat-num">${fmtNum((s.verdicts || {}).FAILED || 0)}</div><div class="stat-label">Checks that did not finish</div></div></div>
        <div class="grid lg:grid-cols-2 gap-4">
          <div class="card card-pad"><h2 class="mb-3">Results</h2><div class="h-60"><canvas id="c1"></canvas></div></div>
          <div class="card card-pad"><h2 class="mb-3">Why meals were flagged</h2><div class="h-60"><canvas id="c2"></canvas></div></div>
          <div class="card card-pad"><h2 class="mb-3">Diet plans by status</h2><div class="h-56"><canvas id="c3"></canvas></div></div>
          <div class="card card-pad"><h2 class="mb-3">Kitchen orders by status</h2><div class="h-56"><canvas id="c4"></canvas></div></div>
        </div>`;
      if (!window.Chart) return;
      Object.values(charts).forEach((c) => c.destroy());
      const base = { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { grid: { display: false } }, y: { beginAtZero: true, grid: { color: '#eef2f6' }, ticks: { precision: 0 } } } };
      const vk = ['SAFE', 'WARNING', 'UNSAFE', 'FAILED'];
      charts.c1 = new Chart($('#c1'), { type: 'bar', data: { labels: vk.map((k) => k === 'FAILED' ? 'Not verified' : k), datasets: [{ data: vk.map((k) => (s.verdicts || {})[k] || 0), backgroundColor: ['#15803d', '#d97706', '#b91c1c', '#64748b'], borderRadius: 3 }] }, options: base });
      const fc = Object.entries(s.findings_by_category || {});
      charts.c2 = new Chart($('#c2'), { type: 'bar', data: { labels: fc.map(([k]) => label(k)), datasets: [{ data: fc.map(([, v]) => v), backgroundColor: '#2a8a8a', borderRadius: 3 }] }, options: { ...base, indexAxis: 'y', scales: { x: { beginAtZero: true, ticks: { precision: 0 } }, y: { grid: { display: false } } } } });
      const pl = Object.entries(s.plans || {});
      charts.c3 = new Chart($('#c3'), { type: 'bar', data: { labels: pl.map(([k]) => label(k)), datasets: [{ data: pl.map(([, v]) => v), backgroundColor: '#17686a', borderRadius: 3 }] }, options: base });
      const od = Object.entries(s.orders || {});
      charts.c4 = new Chart($('#c4'), { type: 'bar', data: { labels: od.map(([k]) => label(k)), datasets: [{ data: od.map(([, v]) => v), backgroundColor: '#17686a', borderRadius: 3 }] }, options: base });
    } else if (t === 'audit') {
      if (!hasRole('auditor', 'physician', 'admin')) { body.innerHTML = '<div class="card empty">The audit log is open to physicians, auditors and administrators.</div>'; return; }
      const logs = (await API.get('/api/v1/audit-logs/?page_size=200')).data;
      body.innerHTML = `<div class="card">${table(['When', 'Who', 'Action', 'Record', 'Result'], logs.map((l) => [fmtTime(l.created_at), esc(l.actor_name), `<code class="text-xs">${esc(l.action)}</code>`, `<span class="text-xs">${esc(label(l.entity_type))} ${esc(String(l.entity_id).slice(0, 8))}</span>`, l.success ? badge('SAFE', 'OK') : badge('UNSAFE', 'Failed')]), 'No entries.')}</div>`;
    } else {
      const tr = (await API.get('/api/v1/transitions/?page_size=200')).data;
      body.innerHTML = `<div class="card">${table(['When', 'Record', 'Change', 'Who', 'Reason'], tr.map((x) => [fmtTime(x.created_at), esc(label(x.entity_type)), `${badge(x.previous_state)} → ${badge(x.new_state)}`, `${esc(x.actor_name)} <span class="muted text-xs">${esc(label(x.actor_role))}</span>`, `<span class="text-xs">${esc(x.reason)}</span>`]), 'No changes.')}</div>`;
    }
  }
  draw(tab);
});

/* ------------------------------------------------------------------ users */
route('users', async (_, el) => {
  const users = await API.all('/api/v1/auth/users/');
  el.innerHTML = `${pageHeader('Users', 'Staff accounts and their roles. Accounts are managed in the Django admin.', '<a class="btn" href="/admin/">Open admin</a>')}
    <div class="card">${table(['Name', 'Email', 'Roles', 'Active'], users.map((u) => [esc(`${u.first_name} ${u.last_name}`), esc(u.email), (u.roles || []).map((r) => badge('info', label(r))).join(' '), u.is_active ? 'Yes' : 'No']))}</div>`;
});
