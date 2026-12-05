/* Pages: home, patients, patient profile, meal check. */

/* ------------------------------------------------------------------ home */
route('home', async (_, el) => {
  const o = (await API.get('/api/v1/overview/')).data;
  const v = o.verdicts_week || {};
  const stat = (n, t, href) => `<a href="${href}" class="stat no-underline hover:no-underline hover:border-brand-500"><div class="stat-num">${fmtNum(n)}</div><div class="stat-label">${esc(t)}</div></a>`;
  el.innerHTML = `
    ${pageHeader(`Hello, ${ME.first_name || ME.email}`, `Today is ${fmtDate(o.today)}. Here is what needs attention.`,
      hasRole('physician', 'dietitian', 'nurse', 'kitchen', 'admin') ? '<a class="btn btn-primary" href="/check/">Check a meal</a>' : '')}
    <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-5">
      ${stat(o.patients, 'Patients on the ward', '/patients/')}
      ${stat(o.plans_waiting_for_doctor, 'Diet plans waiting for a doctor', '/plans/')}
      ${stat(o.orders_active, 'Meal orders in progress', '/kitchen/')}
      ${stat(o.open_alerts, 'Open alerts', '/alerts/')}
    </div>
    <div class="grid lg:grid-cols-3 gap-4">
      <div class="card lg:col-span-2">
        <div class="card-head"><h2>Latest meal checks</h2><a href="/check/" class="text-sm">Run a check</a></div>
        <div id="recent"></div>
      </div>
      <div class="space-y-4">
        <div class="card card-pad">
          <h2>Checks in the last 7 days</h2>
          <div class="mt-3 space-y-2 text-sm">
            ${['SAFE', 'WARNING', 'UNSAFE', 'FAILED'].map((k) => `<div class="flex items-center justify-between">${verdictTag(k)}<span class="tabular-nums font-medium">${fmtNum(v[k] || 0)}</span></div>`).join('')}
          </div>
          <p class="text-xs muted mt-3">Warning means a person must review missing or uncertain information. It is not an approval.</p>
        </div>
        <div class="card" id="todo"></div>
      </div>
    </div>`;
  $('#recent').innerHTML = table(['Patient', 'Meal', 'Result', 'When'], (o.recent_checks || []).map((r) => [
    `<a href="/patients/${r.patient_id}/">${esc(r.patient)}</a>`, esc(r.meal), verdictTag(r.classification), `<a href="/check/?run=${r.id}">${fmtTime(r.created_at)}</a>`]), 'No checks yet.');

  // role-specific to-do list
  const todo = [];
  if (hasRole('physician')) {
    const plans = (await API.all('/api/v1/diet-plans/')).filter((p) => ['SUBMITTED_FOR_DOCTOR', 'DOCTOR_REVIEW'].includes(p.status));
    plans.forEach((p) => todo.push(`<a href="/plans/${p.id}/">Approve or reject “${esc(p.title)}”</a> <span class="muted">· ${esc(p.patient_name)}</span>`));
    const pats = (await API.all('/api/v1/patients/')).filter((p) => ['SUBMITTED', 'UNDER_REVIEW'].includes(p.allergy_profile_state));
    pats.forEach((p) => todo.push(`<a href="/patients/${p.id}/">Review allergy profile</a> <span class="muted">· ${esc(p.full_name)}</span>`));
  }
  if (hasRole('dietitian')) {
    const plans = (await API.all('/api/v1/diet-plans/')).filter((p) => ['DIETITIAN_REVIEW', 'MODIFICATION_REQUIRED', 'DRAFT'].includes(p.status));
    plans.forEach((p) => todo.push(`<a href="/plans/${p.id}/">Finish and send “${esc(p.title)}”</a> <span class="muted">· ${esc(p.patient_name)}</span>`));
  }
  if (hasRole('kitchen')) {
    const n = Object.entries(o.orders_today || {}).filter(([k]) => !['DELIVERED', 'CONSUMED', 'PARTIALLY_CONSUMED', 'CANCELLED', 'REJECTED'].includes(k)).reduce((a, [, c]) => a + c, 0);
    if (n) todo.push(`<a href="/kitchen/">${n} meal order(s) to prepare today</a>`);
  }
  if (hasRole('nurse')) {
    todo.push('<a href="/ward/">Record what patients ate</a>');
    if (o.patients_unverified_allergy) todo.push(`<a href="/patients/">${o.patients_unverified_allergy} patient(s) without a verified allergy profile</a>`);
  }
  if (o.critical_alerts) todo.unshift(`<a href="/alerts/" class="text-red-700 font-medium">${o.critical_alerts} critical alert(s) need a clinician</a>`);
  $('#todo').innerHTML = `<div class="card-head"><h2>Your next steps</h2></div><ul class="card-pad space-y-2 text-sm">${todo.length ? todo.map((t) => `<li>${t}</li>`).join('') : '<li class="muted">Nothing waiting for you.</li>'}</ul>`;
});

/* -------------------------------------------------------------- patients */
route('patients', async (parts, el) => {
  if (parts[0] === 'new') return patientForm(el);
  if (parts[0]) return patientProfile(parts[0], el);
  const pats = await API.all('/api/v1/patients/');
  el.innerHTML = `${pageHeader('Patients', `${pats.length} admitted patients`, hasRole('physician', 'dietitian', 'admin') ? '<a class="btn btn-primary" href="/patients/new/">Register patient</a>' : '')}
    <div class="card"><div class="p-3 border-b border-slate-100"><input id="q" placeholder="Search by name, MRN, ward or bed"></div><div id="list"></div></div>`;
  const draw = (term = '') => {
    const t = term.toLowerCase();
    const rows = pats.filter((p) => !t || [p.full_name, p.hospital_registration_number, p.ward, p.bed_number].join(' ').toLowerCase().includes(t));
    $('#list').innerHTML = table(['Patient', 'MRN', 'Ward / bed', 'Age', 'Allergy record', 'Allergy profile'], rows.map((p) => [
      `<a href="/patients/${p.id}/" class="font-medium">${esc(p.full_name)}</a>`, esc(p.hospital_registration_number), `${esc(p.ward)} · ${esc(p.bed_number)}`,
      `${age(p.date_of_birth)} · ${esc(label(p.sex))}`,
      badge(p.allergy_documentation_status === 'unknown' || p.allergy_documentation_status === 'incomplete' ? 'WARNING' : 'info', label(p.allergy_documentation_status)),
      badge(p.allergy_profile_state)]), 'No patients match.');
  };
  draw();
  $('#q').oninput = (e) => draw(e.target.value);
});

async function patientForm(el) {
  const users = await API.all('/api/v1/auth/users/');
  const opt = (role) => users.filter((u) => (u.roles || []).includes(role)).map((u) => [u.id, `${u.first_name} ${u.last_name}`]);
  el.innerHTML = `${pageHeader('Register patient', 'Allergy status starts as Unknown until a clinician documents it.')}
    <form id="pf" class="card card-pad grid md:grid-cols-3 gap-4 max-w-4xl">
      ${field('hospital_registration_number', 'Hospital registration no. (MRN)', { required: true, placeholder: 'MRN-0007' })}
      ${field('first_name', 'First name', { required: true })}${field('last_name', 'Last name', { required: true })}
      ${field('date_of_birth', 'Date of birth', { type: 'date', required: true })}
      ${selectField('sex', 'Sex', [['female', 'Female'], ['male', 'Male'], ['other', 'Other']])}
      ${field('height_cm', 'Height (cm)', { type: 'number', step: '0.1' })}${field('weight_kg', 'Weight (kg)', { type: 'number', step: '0.1' })}
      ${field('ward', 'Ward', { placeholder: 'Ward 3A' })}${field('bed_number', 'Bed')}
      ${selectField('physician', 'Physician', opt('physician'), { empty: 'Choose…' })}
      ${selectField('assigned_dietitian', 'Dietitian', opt('dietitian'), { empty: 'Choose…' })}
      <div class="md:col-span-3">${textArea('feeding_swallowing_restrictions', 'Feeding or swallowing notes')}</div>
      <div class="md:col-span-3 flex gap-2"><button class="btn btn-primary">Register</button><a class="btn" href="/patients/">Cancel</a></div>
    </form>`;
  $('#pf').onsubmit = async (e) => {
    e.preventDefault();
    const d = formData(e.target);
    Object.keys(d).forEach((k) => { if (d[k] === '') delete d[k]; });
    const res = await act(e.submitter, () => API.post('/api/v1/patients/', d), 'Patient registered');
    if (res) location.href = `/patients/${res.data.id}/`;
  };
}

async function patientProfile(id, el) {
  const [p, diets, ings, runs, plans] = await Promise.all([
    API.get(`/api/v1/patients/${id}/dietary-profile/`).then((r) => r.data),
    API.all('/api/v1/therapeutic-diets/'),
    API.all('/api/v1/ingredients/'),
    API.get(`/api/v1/verification/?patient=${id}&page_size=10`).then((r) => r.data),
    API.all('/api/v1/diet-plans/').then((l) => l.filter((x) => x.patient === id || (x.patient && x.patient.id === id))),
  ]);
  const ingItems = ings.map((i) => [i.id, i.canonical_name]);
  const canEdit = hasRole('physician', 'dietitian', 'admin');
  const state = p.allergy_profile_state;
  const profileActions = [];
  if (hasRole('physician', 'dietitian', 'nurse', 'admin') && ['DRAFT', 'NEEDS_UPDATE'].includes(state)) profileActions.push(['submit', 'Send for review']);
  if (hasRole('physician') && state === 'SUBMITTED') profileActions.push(['start_review', 'Start review']);
  if (hasRole('physician') && state === 'UNDER_REVIEW') { profileActions.push(['verify', 'Verify profile']); profileActions.push(['reject', 'Reject']); }
  if (hasRole('physician', 'dietitian', 'nurse', 'admin') && state === 'REJECTED') profileActions.push(['revise', 'Reopen as draft']);
  if (hasRole('physician', 'dietitian', 'admin') && state === 'VERIFIED') profileActions.push(['needs_update', 'Mark as needing update']);

  el.innerHTML = `
    ${pageHeader(`${p.first_name} ${p.last_name}`, `${esc(p.hospital_registration_number)} · ${esc(p.ward)}, bed ${esc(p.bed_number)} · ${age(p.date_of_birth)} years · ${esc(label(p.sex))}`,
      `<a class="btn" href="/ward/?patient=${id}">Intake</a>${hasRole('physician', 'dietitian', 'admin') ? `<a class="btn" href="/plans/?new=${id}">New diet plan</a>` : ''}<a class="btn btn-primary" href="/check/?patient=${id}">Check a meal</a>`)}
    <div class="grid lg:grid-cols-3 gap-4">
      <div class="lg:col-span-2 space-y-4">
        <div class="card">
          <div class="card-head"><div><h2>Allergies</h2><p class="text-xs muted">An empty list never means “no allergies”. The record status below decides that.</p></div>
            ${canEdit || hasRole('nurse') ? '<button class="btn btn-sm" id="addAllergy">Add allergy</button>' : ''}</div>
          <div class="px-5 py-3 border-b border-slate-100 flex flex-wrap items-center gap-3 text-sm">
            <span class="muted">Allergy record:</span> ${badge(['unknown', 'incomplete'].includes(p.allergy_documentation_status) ? 'WARNING' : 'info', label(p.allergy_documentation_status))}
            ${canEdit ? '<button class="btn btn-sm" id="docStatus">Change</button>' : ''}
            <span class="muted ml-2">Profile:</span> ${badge(state)}
            ${profileActions.map(([a, t]) => `<button class="btn btn-sm ${a === 'verify' ? 'btn-primary' : a === 'reject' ? 'btn-danger' : ''}" data-profile="${a}">${esc(t)}</button>`).join('')}
          </div>
          ${table(['Allergen', 'Status', 'Severity', 'Reaction', 'Checked by', ''], (p.allergies || []).map((a) => [
            `<span class="font-medium">${esc(a.ingredient_name || a.original_recorded_name)}</span>${a.ingredient ? '' : ' <span class="tag tag-amber">not linked</span>'}`,
            badge(a.verification_status), badge(a.severity, label(a.severity)), esc(a.reaction_description), esc(a.verified_by_name || '—'),
            hasRole('physician') ? `<button class="btn btn-sm" data-verify="${a.id}">Update status</button>` : '']), 'No allergy recorded.')}
          ${state !== 'VERIFIED' ? '<p class="px-5 py-3 text-xs text-amber-800 bg-amber-50 border-t border-amber-100">Until a physician verifies this profile, every meal check for this patient ends at Warning at best.</p>' : ''}
        </div>
        <div class="card">
          <div class="card-head"><h2>Recent meal checks</h2><a class="text-sm" href="/check/?patient=${id}">Run a check</a></div>
          ${table(['Meal', 'Result', 'Reason', 'When'], runs.map((r) => [esc(r.meal_name), verdictTag(r.classification), `<span class="text-xs">${esc((r.headline || '').replace(/^(SAFE|WARNING|UNSAFE) - /, ''))}</span>`, `<a href="/check/?run=${r.id}">${fmtTime(r.created_at)}</a>`]), 'No checks yet.')}
        </div>
        <div class="card">
          <div class="card-head"><h2>Diet plans</h2></div>
          ${table(['Plan', 'Dates', 'Status'], plans.map((x) => [`<a href="/plans/${x.id}/">${esc(x.title)}</a>`, `${fmtDate(x.start_date)} – ${fmtDate(x.end_date)}`, badge(x.status)]), 'No plans yet.')}
        </div>
      </div>
      <div class="space-y-4">
        <div class="card card-pad">
          <h2 class="mb-3">Patient</h2>
          <dl class="kv">
            <dt>Height / weight</dt><dd>${fmtNum(p.height_cm)} cm · ${fmtNum(p.weight_kg, 1)} kg</dd>
            <dt>BMI</dt><dd>${fmtNum(p.bmi, 1)}</dd>
            <dt>Admission</dt><dd>${esc(label(p.admission_status))}</dd>
            <dt>Feeding notes</dt><dd>${esc(p.feeding_swallowing_restrictions || '—')}</dd>
          </dl>
        </div>
        <div class="card">
          <div class="card-head"><h2>Prescribed diets</h2>${canEdit ? '<button class="btn btn-sm" id="addDiet">Assign</button>' : ''}</div>
          <ul class="card-pad space-y-2 text-sm">${(p.therapeutic_diets || []).map((d) => `<li class="flex justify-between items-center"><span>${esc(d.name)}</span>${canEdit ? `<button class="btn btn-sm btn-ghost" data-undiet="${d.id}">Remove</button>` : ''}</li>`).join('') || '<li class="muted">None</li>'}</ul>
        </div>
        <div class="card">
          <div class="card-head"><h2>Daily nutrition targets</h2>${canEdit ? '<button class="btn btn-sm" id="addTarget">Add</button>' : ''}</div>
          ${table(['Nutrient', 'Min', 'Target', 'Max', ''], (p.nutrition_targets || []).map((t) => [esc(label(t.nutrient_code)), fmtNum(t.min_value), fmtNum(t.target_value), fmtNum(t.max_value),
            t.is_approved ? '<span class="tag tag-green">approved</span>' : (hasRole('physician') ? `<button class="btn btn-sm" data-approve-target="${t.id}">Approve</button>` : '<span class="tag tag-amber">not approved</span>')]), 'No targets.')}
        </div>
        <div class="card">
          <div class="card-head"><h2>Conditions</h2>${canEdit ? '<button class="btn btn-sm" id="addCond">Add</button>' : ''}</div>
          <ul class="card-pad space-y-1 text-sm">${(p.medical_conditions || []).map((c) => `<li>${esc(c.condition_name)} <span class="muted">${esc(c.icd_code || c.condition_code)}</span></li>`).join('') || '<li class="muted">None recorded</li>'}</ul>
        </div>
        <div class="card">
          <div class="card-head"><h2>Restrictions and preferences</h2>${canEdit ? '<button class="btn btn-sm" id="addPref">Add preference</button>' : ''}</div>
          <ul class="card-pad space-y-1 text-sm">
            ${(p.dietary_restrictions || []).map((r) => `<li>${badge(r.is_critical ? 'critical' : 'info', r.restriction_type)} ${esc(r.notes || JSON.stringify(r.value))}</li>`).join('')}
            ${(p.preferences || []).map((r) => `<li>${badge('info', label(r.preference_type))} ${esc(r.key)}</li>`).join('')}
            ${!(p.dietary_restrictions || []).length && !(p.preferences || []).length ? '<li class="muted">None</li>' : ''}
          </ul>
        </div>
      </div>
    </div>`;

  const reload = () => patientProfile(id, el);
  $$('[data-profile]').forEach((b) => b.onclick = () => {
    const action = b.dataset.profile;
    modal(b.textContent, textArea('reason', action === 'reject' ? 'Reason (required)' : 'Note (optional)', { required: action === 'reject' }), {
      submitText: b.textContent, danger: action === 'reject',
      onSubmit: async (d) => { const r = await API.post(`/api/v1/patients/${id}/allergy-profile/`, { action, reason: d.reason }); toast(`Allergy profile is now ${label(r.data.allergy_profile_state)}`); reload(); },
    });
  });
  if ($('#docStatus')) $('#docStatus').onclick = () => modal('Allergy record status', `
      ${selectField('status', 'Status', [['known_allergies', 'Known allergies'], ['no_known_allergy', 'No known allergy (documented)'], ['unknown', 'Unknown'], ['incomplete', 'Incomplete']], { value: p.allergy_documentation_status })}
      ${textArea('reason', 'Reason')}<p class="text-xs muted">Changing this re-checks the patient's meals and active plans.</p>`, {
    onSubmit: async (d) => { await API.post(`/api/v1/patients/${id}/allergy-status/`, d); toast('Allergy record updated'); reload(); },
  });
  if ($('#addAllergy')) $('#addAllergy').onclick = () => modal('Add allergy', `
      ${pickerHtml('ingredient', 'Allergen (from the ingredient registry)', ingItems, { required: true })}
      <div class="grid grid-cols-2 gap-3">
        ${selectField('verification_status', 'Status', [['suspected', 'Suspected'], ['unverified', 'Unverified'], ...(hasRole('physician') ? [['confirmed', 'Confirmed']] : [])])}
        ${selectField('severity', 'Severity', [['mild', 'Mild'], ['moderate', 'Moderate'], ['severe', 'Severe'], ['critical', 'Critical (anaphylaxis)']], { value: 'moderate' })}
      </div>
      ${textArea('reaction_description', 'Reaction seen')}`, {
    onSubmit: async (d) => {
      const ing = pickId(ingItems, d.ingredient_label);
      if (!ing) throw new Error('Pick an allergen from the list. If it is missing, register it under Ingredients first.');
      await API.post(`/api/v1/patients/${id}/allergies/`, { ingredient: ing, original_recorded_name: d.ingredient_label, verification_status: d.verification_status, severity: d.severity, reaction_description: d.reaction_description, recorded_date: today() });
      toast('Allergy added. The profile needs review again.'); reload();
    },
  });
  $$('[data-verify]').forEach((b) => b.onclick = () => modal('Update allergy status', `
      ${selectField('verification_status', 'Status', [['confirmed', 'Confirmed'], ['suspected', 'Suspected'], ['ruled_out', 'Ruled out'], ['inactive', 'Inactive']])}
      ${textArea('clinical_notes', 'Clinical note')}`, {
    onSubmit: async (d) => { await API.post(`/api/v1/allergies/${b.dataset.verify}/verify/`, d); toast('Allergy updated; affected meals and plans were re-checked'); reload(); },
  }));
  if ($('#addDiet')) $('#addDiet').onclick = () => modal('Assign therapeutic diet', `${selectField('diet', 'Diet', diets.map((d) => [d.id, d.name]), { required: true })}${textArea('notes', 'Note')}`, {
    onSubmit: async (d) => { await API.post(`/api/v1/patients/${id}/diets/`, d); toast('Diet assigned'); reload(); },
  });
  $$('[data-undiet]').forEach((b) => b.onclick = () => act(b, async () => { await API.del(`/api/v1/patient-diets/${b.dataset.undiet}/`); reload(); }, 'Diet removed'));
  if ($('#addTarget')) $('#addTarget').onclick = () => modal('Add daily target', `
      ${selectField('nutrient_code', 'Nutrient', NUTRIENT_ORDER.map((k) => [k, `${label(k)} (${UNITS[k]})`]))}
      <div class="grid grid-cols-3 gap-3">${field('min_value', 'Min', { type: 'number', step: 'any' })}${field('target_value', 'Target', { type: 'number', step: 'any' })}${field('max_value', 'Max', { type: 'number', step: 'any' })}</div>
      <p class="text-xs muted">Targets are prescribed by a clinician. Only physician-approved limits are used as hard limits in planning.</p>`, {
    onSubmit: async (d) => {
      const body = { nutrient_code: d.nutrient_code, unit: UNITS[d.nutrient_code], period: 'daily' };
      ['min_value', 'target_value', 'max_value'].forEach((k) => { if (d[k] !== '') body[k] = d[k]; });
      await API.post(`/api/v1/patients/${id}/targets/`, body); toast('Target added'); reload();
    },
  });
  $$('[data-approve-target]').forEach((b) => b.onclick = () => act(b, async () => { await API.post(`/api/v1/patient-targets/${b.dataset.approveTarget}/approve/`); reload(); }, 'Target approved'));
  if ($('#addCond')) $('#addCond').onclick = () => modal('Add condition', `${field('condition_name', 'Condition', { required: true, placeholder: 'Hypertension' })}<div class="grid grid-cols-2 gap-3">${field('condition_code', 'Code used by rules', { placeholder: 'HTN' })}${field('icd_code', 'ICD-10', { placeholder: 'I10' })}</div>`, {
    onSubmit: async (d) => { await API.post(`/api/v1/patients/${id}/conditions/`, d); toast('Condition added'); reload(); },
  });
  if ($('#addPref')) $('#addPref').onclick = () => modal('Add preference', `${selectField('preference_type', 'Type', [['like', 'Likes'], ['dislike', 'Dislikes']])}${field('key', 'Food', { required: true, placeholder: 'chicken' })}<p class="text-xs muted">Preferences only change the ranking of safe meals. They never override a safety rule.</p>`, {
    onSubmit: async (d) => { await API.post(`/api/v1/patients/${id}/preferences/`, d); toast('Preference added'); reload(); },
  });
}

/* ------------------------------------------------------- check a meal */
const PIPELINE = [['patient_profile_retrieval', 'Patient profile retrieval'], ['meal_and_recipe_retrieval', 'Meal and recipe retrieval'], ['ingredient_normalization', 'Ingredient normalisation'],
  ['ingredient_composition_resolution', 'Composition resolution'], ['allergy_conflict_detection', 'Allergy conflict detection'], ['cross_contact_evaluation', 'Cross-contact evaluation'],
  ['medical_condition_evaluation', 'Medical condition rules'], ['therapeutic_diet_evaluation', 'Therapeutic diet rules'], ['nutritional_evaluation', 'Nutrition evaluation'],
  ['rule_conflict_resolution', 'Rule conflict resolution'], ['safety_classification', 'Safety classification'], ['explanation_generation', 'Explanation generation']];
const STAGE_NAMES = {
  PROFILE_LOADING: 'Patient profile', MEAL_LOADING: 'Meal and recipe', INGREDIENT_VALIDATION: 'Ingredient names', COMPOSITION_RESOLUTION: 'Ingredient make-up',
  ALLERGY_CHECK: 'Allergies', CROSS_CONTACT_CHECK: 'Cross-contact', MEDICAL_RULE_CHECK: 'Medical rules', THERAPEUTIC_DIET_CHECK: 'Prescribed diets',
  NUTRITION_CHECK: 'Nutrition', CONFLICT_RESOLUTION: 'Combine findings', CLASSIFICATION: 'Classify', EXPLANATION: 'Explain', RESULT_GENERATION: 'Result',
};
const VERDICT_TEXT = {
  SAFE: 'No conflict found in verified data. This is not a promise that the meal is allergen-free.',
  WARNING: 'A person must review this meal. Some information is missing or uncertain. This is not an approval.',
  UNSAFE: 'Do not serve this meal to this patient. It cannot be approved.',
  FAILED: 'The check did not finish, so the meal is not verified. Try again.',
};

route('check', async (_, el) => {
  const [pats, meals] = await Promise.all([API.all('/api/v1/patients/'), API.all('/api/v1/meals/?is_active=true')]);
  const pre = { patient: qs('patient') || '', meal: qs('meal') || '' };
  el.innerHTML = `${pageHeader('Check a meal', 'Pick a patient and a meal. The check runs on the server against the patient’s current verified record.')}
    <form id="cf" class="card card-pad grid md:grid-cols-[1fr_1fr_auto] gap-3 items-end mb-5">
      ${selectField('patient_id', 'Patient', pats.map((p) => [p.id, `${p.full_name} · ${p.ward} ${p.bed_number}`]), { value: pre.patient, required: true, empty: 'Choose a patient…' })}
      ${selectField('meal_id', 'Meal', meals.map((m) => [m.id, `${m.name} · ${label(m.category)}`]), { value: pre.meal, required: true, empty: 'Choose a meal…' })}
      <button class="btn btn-primary">Run check</button>
    </form>
    <div id="result"></div>`;
  $('#cf').onsubmit = async (e) => {
    e.preventDefault();
    const d = formData(e.target);
    $('#result').innerHTML = '<div class="empty">Checking…</div>';
    const r = await act(e.submitter, () => API.post('/api/v1/verification/check/', d));
    if (r) { history.replaceState(null, '', `/check/?run=${r.data.id}`); showRun(r.data); } else $('#result').innerHTML = '';
  };
  if (pre.patient && pre.meal && !qs('run')) $('#cf').requestSubmit();
  if (qs('run')) {
    const r = (await API.get(`/api/v1/verification/${qs('run')}/`)).data;
    $('[name=patient_id]').value = r.patient_id; $('[name=meal_id]').value = r.meal_id;
    showRun(r);
  }
});

function showRun(run) {
  const rep = run.report || {};
  const cls = run.classification || 'FAILED';
  const findings = rep.findings || [];
  const checks = rep.mandatory_checks || [];
  const traces = rep.rule_traces || [];
  const stages = rep.stage_results || [];
  const needed = rep.additional_information_required || [];
  const sevOrder = { critical: 0, major: 1, high: 1, warning: 2, moderate: 2, minor: 3, info: 4 };
  findings.sort((a, b) => (sevOrder[a.severity] ?? 5) - (sevOrder[b.severity] ?? 5));
  const nut = (rep.nutrition || rep._nutrition || {}).nutrients;
  $('#result').innerHTML = `
    <div class="grid lg:grid-cols-3 gap-4">
      <div class="lg:col-span-2 space-y-4">
        <div class="verdict verdict-${cls}">
          <div class="flex flex-wrap items-baseline justify-between gap-2">
            <div class="text-3xl font-bold tracking-tight">${esc(cls === 'FAILED' ? 'NOT VERIFIED' : cls)}</div>
            <div class="text-sm">${esc(run.patient_name)} · ${esc(run.meal_name)} (recipe v${esc(run.meal_version)})</div>
          </div>
          <p class="mt-1 font-medium">${esc(VERDICT_TEXT[cls] || '')}</p>
          <p class="mt-2 text-sm">${esc((run.headline || '').replace(/^(SAFE|WARNING|UNSAFE) - /, '').replace(/^not approved: /, ''))}</p>
        </div>
        <div class="card">
          <div class="card-head"><h2>Findings</h2><span class="text-xs muted">${findings.length} found</span></div>
          ${findings.length ? `<ul class="divide-y divide-slate-100">${findings.map((f) => `
            <li class="px-5 py-3 flex gap-3">
              <div class="pt-0.5">${badge(f.severity === 'critical' ? 'UNSAFE' : 'WARNING', f.severity === 'critical' ? 'Blocks' : 'Review')}</div>
              <div class="min-w-0"><p class="text-sm">${esc(f.explanation)}</p>
                <p class="text-xs muted mt-0.5">${esc(label(f.conflict_category))} · rule ${esc(f.rule_id || '—')} · matched by ${esc(label(f.matching_method || 'n/a'))}</p></div>
            </li>`).join('')}</ul>` : '<div class="empty">No conflicts found.</div>'}
        </div>
        ${needed.length ? `<div class="card card-pad"><h2>What would change this result</h2><ul class="list-disc ml-5 mt-2 text-sm space-y-1">${needed.map((n) => `<li>${esc(typeof n === 'string' ? n : n.message || JSON.stringify(n))}</li>`).join('')}</ul></div>` : ''}
        <div class="card">
          <div class="card-head"><h2>Rules applied</h2></div>
          ${table(['Rule', 'Result', 'How it was evaluated'], traces.map((t) => [
            `${esc(t.rule_name || t.rule_id)}${/^[0-9a-f]{8}-/.test(t.rule_id) ? '' : `<div class="text-xs muted">${esc(t.rule_id)}</div>`}`,
            t.result === 'NOT_EVALUATED_AT_MEAL_LEVEL' ? badge('info', 'Daily rule') : t.passed === true ? badge('SAFE', 'Pass') : t.passed === false ? badge('UNSAFE', 'Fail') : badge('WARNING', 'Unknown'),
            t.result === 'NOT_EVALUATED_AT_MEAL_LEVEL' ? '<span class="text-xs muted">Checked against the whole day in diet planning and intake tracking, not per meal.</span>' : `<code class="text-xs">${esc(((t.details || {}).evaluation || []).join('; ') || (t.details || {}).error || t.result || '')}</code>`]), 'No diet or medical rules apply to this patient.')}
        </div>
      </div>
      <div class="space-y-4">
        <div class="card">
          <div class="card-head"><h2>Completeness checks</h2></div>
          <ul class="card-pad space-y-2 text-sm">${checks.map((c) => `<li class="flex gap-2"><span class="${c.passed ? 'text-green-700' : 'text-red-700'} font-semibold w-10 shrink-0">${c.passed ? 'Pass' : 'Fail'}</span><span>${esc(c.label)}${c.detail ? `<span class="block text-xs muted">${esc(c.detail)}</span>` : ''}</span></li>`).join('') || '<li class="muted">Not available</li>'}</ul>
          <p class="px-5 pb-4 text-xs muted">Safe needs every check to pass. A missing value is never read as zero.</p>
        </div>
        <div class="card">
          <div class="card-head"><h2>Verification pipeline</h2><span class="text-xs muted">Run ${esc(label(run.status))}</span></div>
          <ol class="card-pad space-y-1.5">${PIPELINE.map(([k, n], i) => { const done = (rep.checks_performed || []).includes(k) || (k === 'explanation_generation' && rep.explanation); return `<li class="step"><span class="w-5 h-5 rounded-full inline-flex items-center justify-center text-[10px] ${done ? 'bg-green-100 text-green-800' : 'bg-slate-100 text-slate-500'}">${i + 1}</span>${esc(n)}${done ? '' : ' <span class="muted">(not reached)</span>'}</li>`; }).join('')}</ol>
        </div>
        <div class="card card-pad space-y-2">
          ${cls !== 'SAFE' ? `<a class="btn btn-primary w-full" href="#" id="altBtn">Suggest safer alternatives</a>` : ''}
          <button class="btn w-full" id="recheckBtn">Run again</button>
          <a class="btn w-full" href="/meals/${run.meal_id}/">Open meal</a>
          <a class="btn w-full" href="/patients/${run.patient_id}/">Open patient</a>
          <p class="text-xs muted pt-1">Engine ${esc(run.engine_version)} · ${fmtTime(run.completed_at || run.created_at)} · input ${esc((run.input_hash || '').slice(0, 10))}</p>
        </div>
      </div>
    </div>
    <div id="alts" class="mt-4"></div>`;
  $('#recheckBtn').onclick = async (e) => {
    const r = await act(e.target, () => API.post('/api/v1/verification/check/', { patient_id: run.patient_id, meal_id: run.meal_id }), 'Checked again');
    if (r) { history.replaceState(null, '', `/check/?run=${r.data.id}`); showRun(r.data); }
  };
  if ($('#altBtn')) $('#altBtn').onclick = async (e) => {
    e.preventDefault();
    $('#alts').innerHTML = '<div class="empty">Checking alternatives for this patient…</div>';
    const r = await act(e.target, () => API.post('/api/v1/recommendations/alternatives/', { patient_id: run.patient_id, meal_id: run.meal_id, limit: 5, include_warnings: true }));
    if (!r) { $('#alts').innerHTML = ''; return; }
    renderAlternatives(r.data, run);
  };
}

function renderAlternatives(data, run) {
  const items = data.alternatives || data.results || data || [];
  $('#alts').innerHTML = `<div class="card"><div class="card-head"><div><h2>Alternatives for ${esc(run.patient_name)}</h2>
      <p class="text-xs muted">Each option was checked for this patient first. Unsafe meals are never listed. Ranked by how close the nutrition is to the original.</p></div></div>
    ${(data.paused || data.blocked) ? `<p class="card-pad text-sm text-red-700">${esc(data.reason || data.message || 'Recommendations are paused for this patient.')}</p>` : ''}
    ${table(['Meal', 'Result', 'Nutrition match', 'Compared with the original', ''], (Array.isArray(items) ? items : []).map((a) => [
      `<span class="font-medium">${esc(a.meal_name || a.name)}</span><div class="text-xs muted">${esc(label(a.category))}</div>`, verdictTag(a.classification),
      a.score !== undefined && a.score !== null ? `${fmtNum(a.score * 100)}%${a.data_coverage < 1 ? `<div class="text-xs muted">${fmtNum(a.data_coverage * 100)}% of data known</div>` : ''}` : '—',
      `<span class="text-xs">${esc((a.explanation || '').replace(' A recommendation is not an approval.', ''))}</span>`,
      `<a class="btn btn-sm" href="/check/?patient=${run.patient_id}&meal=${a.meal_id}">Check</a>`]), data.message || 'No safe alternative was found in this category.')}</div>`;
}
