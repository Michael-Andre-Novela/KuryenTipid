/* Phase 4.1: UI and archived examples only. No solver is implemented here. */
(() => {
  'use strict';
  const data = window.KURYENTIPID_DEMO;
  const container = document.getElementById('page-content');
  if (!data || data.schemaVersion !== 1) {
    container.textContent = 'The saved research data could not load. Keep index.html, styles.css, app.js and demo-data.js in the same folder.';
    return;
  }
  const REPO = 'https://github.com/Michael-Andre-Novela/KuryenTipid';
  const SOURCE = `${REPO}/blob/${data.sourceCommit}/`;
  const pages = {
    overview: ['Overview', 'Your household, within budget.', 'Explore an everyday energy plan that keeps your essential activities covered.'],
    household: ['Household setup', 'Start with your everyday needs.', 'Set the budget, appliance power, and activity hours your household needs.'],
    plan: ['Budget plan', 'Make the most of your budget.', 'See how a saved Genetic Algorithm run allocates daily activity hours.'],
    adaptive: ['Adaptive recovery', 'When things change, your plan can too.', 'Compare continuing the old plan with a saved recalculation for the remaining days.'],
    research: ['Research notes', 'A clear view of the evidence.', 'The model, assumptions, and archived experiments behind this interface.']
  };
  const planLabels = {full_desired: 'All desired hours affordable', moderate_constraint: 'Moderate budget', tight_constraint: 'Tight budget', essential_shortfall: 'Essential shortfall'};
  const state = {profileId: 'H01', page: 'overview', planType: 'moderate_constraint', overrun: 10, rateChange: 0, draft: null, dirty: false};
  const $ = (selector) => document.querySelector(selector);
  const esc = (value) => String(value).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const icon = (name) => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const number = (value, decimals = 2) => Number(value).toLocaleString('en-PH', {minimumFractionDigits: decimals, maximumFractionDigits: decimals});
  const money = value => `₱${number(value)}`;
  const percent = value => `${number(value * 100)}%`;
  const hours = value => number(value, Number.isInteger(value) ? 0 : 1);
  const profile = () => data.profiles.find(item => item.id === state.profileId);
  const plan = (type = state.planType) => profile().plans.find(item => item.type === type);
  const pill = (label, kind = '', name = 'check') => `<span class="pill ${kind}">${icon(name)}${esc(label)}</span>`;
  const sourceLink = (path, label) => `<a href="${SOURCE}${path}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`;
  const activityIcon = id => id === 'cooling' ? 'fan' : id === 'lighting' ? 'light' : id === 'entertainment' ? 'tv' : 'laptop';
  const announce = text => { $('#announcer').textContent = text; };

  function resetDraft(type = 'moderate_constraint') {
    const p = profile();
    state.draftScenario = type;
    state.draft = {budget: plan(type).budget, rate: p.rate, days: p.days, fixedEnergy: p.fixedEnergy, activities: p.activities.map(a => ({...a}))};
    state.dirty = false;
  }

  function stats(p, current) {
    return `<div class="stats-grid">
      <section class="stat-card"><div class="stat-heading">Projected cycle cost ${icon('wallet')}</div><p class="stat-number">${money(current.cost)}</p><p class="stat-sub">of ${money(current.budget)} budget · ${current.days} days</p></section>
      <section class="stat-card"><div class="stat-heading">Activity fulfillment ${icon('chart')}</div><p class="stat-number">${percent(current.hafi)} <span class="unit">HAFI</span></p><p class="stat-sub">Essentials-only baseline: ${percent(p.hafiFloor)}</p></section>
      <section class="stat-card"><div class="stat-heading">Required minimums ${icon('shield')}</div><p class="stat-number">All met</p><p class="stat-sub">${p.activities.filter(a=>a.minHours>0).length} activities with required hours protected</p></section>
    </div>`;
  }

  function activityChart(p, current, title = 'Your daily activity plan') {
    return `<section class="panel"><div class="panel-heading"><div><h2>${esc(title)}</h2><p class="panel-subtitle">Saved allocation · ${planLabels[current.type] || 'Recalculated remaining usage'}</p></div><a class="small-link" href="#household" data-load-plan="${current.type || 'moderate_constraint'}">View inputs</a></div>
      <div class="legend"><span><i></i>Allocated hours</span><span><i class="target"></i>Desired hours</span><span><i class="minimum"></i>Required minimum</span></div>
      ${p.activities.map((a,i) => `<div class="activity-row"><div class="activity-symbol ${esc(a.id)}">${icon(activityIcon(a.id))}</div><div><div class="activity-info"><strong>${esc(a.name)}</strong><span><strong>${hours(current.allocationHours[i])} h</strong> / ${hours(a.targetHours)} h desired</span></div><div class="activity-track" role="img" aria-label="${esc(a.name)}: ${hours(current.allocationHours[i])} allocated, ${hours(a.minHours)} minimum, ${hours(a.targetHours)} desired hours per day"><div class="activity-fill" style="width:${current.allocationHours[i]/a.targetHours*100}%"></div>${a.minHours>0?`<span class="minimum-marker" style="left:${a.minHours/a.targetHours*100}%"></span>`:''}</div><div class="activity-meta"><span>${a.minHours>0?`${hours(a.minHours)} h minimum met`:'No required minimum'}</span><span>${number(a.watts,0)} W · ${number(current.allocationHours[i]/a.targetHours*100,0)}% of target</span></div></div></div>`).join('')}
      <div class="panel-note">${icon('clock')}<p>These are hours per day, repeated across the period. The plan does not assign clock times.</p></div>
    </section>`;
  }

  function budgetPanel(p, current) {
    const fixedCost = p.fixedEnergy * current.days * current.rate;
    const adjustableCost = current.cost - current.incurred - fixedCost;
    const unused = current.budget - current.cost;
    const fixedAngle = fixedCost/current.budget*360;
    const usedAngle = current.cost/current.budget*360;
    return `<section class="panel budget-panel"><div class="panel-heading"><div><h2>Where the budget goes</h2><p class="panel-subtitle">${number(current.energy,3)} kWh per day · ${money(current.rate)}/kWh</p></div></div>
      <div class="budget-ring" style="background:conic-gradient(var(--green) 0deg ${fixedAngle}deg,#a4c96c ${fixedAngle}deg ${usedAngle}deg,#e8eeea ${usedAngle}deg 360deg)" role="img" aria-label="Fixed load ${money(fixedCost)}, adjustable activities ${money(adjustableCost)}, unspent budget ${money(unused)}"><div class="ring-label"><small>Projected cost</small><strong>${money(current.cost)}</strong><span>within ${money(current.budget)}</span></div></div>
      <div class="budget-breakdown"><div class="cost-row"><span><i></i>Fixed load</span><strong>${money(fixedCost)}</strong></div><div class="cost-row"><span><i class="adjustable"></i>Activities</span><strong>${money(adjustableCost)}</strong></div><div class="cost-row"><span><i class="unspent"></i>Unspent</span><strong>${money(unused)}</strong></div><div class="cost-row total"><span>Cycle budget</span><strong>${money(current.budget)}</strong></div></div><p class="budget-foot">Fixed load: ${number(p.fixedEnergy,2)} kWh/day. Included in cost; excluded from HAFI.</p></section>`;
  }

  function hafiExplanation(p, current) {
    const normalized = p.hafiFloor < 1 ? (current.hafi-p.hafiFloor)/(1-p.hafiFloor) : null;
    return `<details class="details"><summary>How should I read the HAFI score?</summary><p>HAFI is the average of each activity's allocated hours divided by its desired hours. Every activity has equal weight. The required minimum hours already account for ${percent(p.hafiFloor)}; the saved plan reaches ${percent(current.hafi)}.</p>${normalized!==null?`<p>Normalized progress above the essentials-only baseline is ${percent(normalized)}. This is a rescaling of HAFI, not a different optimization objective.</p>`:''}<p>Equal weighting can favor completing a shorter activity before adding more hours to another. Required minimums remain protected. HAFI measures duration fulfillment, not comfort, satisfaction, or electricity savings.</p></details>`;
  }

  function overview() {
    const p = profile(), current = plan('moderate_constraint');
    return `${stats(p,current)}<div class="overview-grid">${activityChart(p,current)}${budgetPanel(p,current)}</div>
      <section class="focus-banner">${icon('refresh')}<div><h3>Spending changed halfway through the month?</h3><p>See how a new plan can fit the remaining budget, including a change in electricity rate.</p></div><a class="button button-secondary" href="#adaptive">Explore recovery</a></section>
      ${hafiExplanation(p,current)}<p class="source-line">Saved sample: ${esc(current.scenarioId)} · seed ${current.seed} · ${sourceLink('results/ga_independent_runs.csv','View the archived run')}</p>`;
  }

  function shortfallCard(current, p) {
    const minimumCost = current.incurred + current.days * current.rate * p.energyMin;
    return `<section class="shortfall-card">${icon('alert')}<div><h2>The budget cannot cover the required minimums.</h2><p>Even the essentials-only allocation exceeds this budget. The system reports the gap and keeps your required hours intact.</p><div class="shortfall-amount">${money(current.shortfall)}<small>Additional budget needed under these assumptions</small></div><p class="no-margin">Minimum projected cycle cost: <strong>${money(minimumCost)}</strong> · Budget: <strong>${money(current.budget)}</strong>. No GA plan was generated for this case.</p></div></section>`;
  }

  function budgetPlan() {
    const p = profile(), current = plan();
    const choices = `<div class="scenario-bar"><label class="field" for="plan-type"><span>Saved budget scenario</span><select id="plan-type">${Object.entries(planLabels).map(([key,value])=>`<option value="${key}" ${key===state.planType?'selected':''}>${value}</option>`).join('')}</select></label><p>Choose an archived scenario. Each has its own tested budget; this control does not launch a new optimization.</p></div>`;
    if (current.status !== 'FEASIBLE') return `${choices}${shortfallCard(current,p)}<section class="panel"><h2>What happens next in the finished app?</h2><p class="metric-explanation">You can review the budget or edit your stated activity needs. Essential requirements are never silently reduced to make a plan appear affordable.</p><a class="button button-secondary" href="#household" data-load-plan="${current.type}">Review household inputs</a></section><p class="source-line">${sourceLink('results/scenarios.csv','Source: archived analytical feasibility checks')}</p>`;
    return `${choices}${stats(p,current)}${activityChart(p,current,'Daily hours in the saved plan')}<section class="panel plan-detail"><div class="panel-heading"><div><h2>Plan details</h2><p class="panel-subtitle">Average power assumptions · half-hour decision increments</p></div>${pill('All required minimums met')}</div><div class="table-wrap"><table class="data-table"><thead><tr><th scope="col">Activity</th><th scope="col" class="number">Minimum</th><th scope="col" class="number">Allocated</th><th scope="col" class="number">Desired</th><th scope="col" class="number">kWh/day</th></tr></thead><tbody>${p.activities.map((a,i)=>`<tr><td>${esc(a.name)}</td><td class="number">${hours(a.minHours)} h</td><td class="number">${hours(current.allocationHours[i])} h</td><td class="number">${hours(a.targetHours)} h</td><td class="number">${number(a.watts*current.allocationHours[i]/1000,4)}</td></tr>`).join('')}<tr><td>Fixed load</td><td colspan="3">Outside the activity-duration objective</td><td class="number">${number(p.fixedEnergy,4)}</td></tr></tbody></table></div>${hafiExplanation(p,current)}</section>
      <section class="panel plan-detail"><div class="panel-heading"><div><h2>What did this GA run contribute?</h2><p class="panel-subtitle">Recorded diagnostics for seed ${current.seed} · no simulated convergence curve</p></div></div><div class="diagnostic-grid"><div class="diagnostic">Initial population best<strong>${percent(current.initialHafi)}</strong><small>Before evolution</small></div><div class="diagnostic">Repair-only reference<strong>${percent(current.repairOnlyHafi)}</strong><small>All-desired vector after repair</small></div><div class="diagnostic">Final HAFI<strong>${percent(current.hafi)}</strong><small>First reached in generation ${current.firstGeneration}</small></div></div><p class="metric-explanation">Initialization and repair can already produce strong solutions. A matching initial and final score means evolution did not improve HAFI in this particular run.</p><p class="source-line">${sourceLink('results/ga_independent_runs.csv',`Archived record: ${current.scenarioId}, seed ${current.seed}`)}</p></section>`;
  }

  function draftLocked() {
    return `<section class="empty-state">${icon('sliders')}<h2>Your edited household needs a new calculation.</h2><p>Saved results are hidden because your inputs changed. The next development step will connect this draft to the Python GA. You can still check whether your essential usage fits the budget.</p><div class="form-actions"><a href="#household" class="button button-primary">Return to household setup</a><button type="button" class="button button-secondary" data-action="reset">Reset to saved sample</button></div></section>`;
  }

  function field(label, key, unit, step='0.01', min='0') {
    return `<label class="field"><span>${esc(label)}</span><input type="number" data-field="${key}" value="${state.draft[key]}" min="${min}" step="${step}" required><small>${esc(unit)}</small></label>`;
  }

  function household() {
    const d = state.draft;
    return `<div id="draft-status">${draftStatus()}</div><div class="form-columns"><form id="household-form" class="panel" novalidate><div class="panel-heading"><div><h2>Household essentials</h2><p class="panel-subtitle">Starting example: ${planLabels[state.draftScenario]}. Drafts last only until this page reloads.</p></div></div><div class="form-grid">${field('Billing-cycle budget','budget','PHP for this whole cycle')}${field('Effective electricity rate','rate','PHP/kWh · applied uniformly','0.0001','0.0001')}${field('Billing-cycle days','days','Whole days for this fresh plan','1','1')}${field('Fixed daily energy','fixedEnergy','kWh/day · include only loads outside the activities below','0.001')}</div><hr class="section-divider"><div class="section-heading"><div><h2>Everyday activities</h2><p class="panel-subtitle">Daily durations in hours · minimum ≤ desired ≤ availability</p></div><button type="button" class="button button-secondary" data-action="add">${icon('plus')}Add activity</button></div><div class="table-wrap"><table class="data-table edit-table"><thead><tr><th scope="col">Activity</th><th scope="col">Average watts</th><th scope="col">Minimum h</th><th scope="col">Desired h</th><th scope="col">Available h</th><th scope="col"><span class="sr-only">Remove</span></th></tr></thead><tbody>${d.activities.map((a,i)=>`<tr><td><input class="activity-name-input" type="text" maxlength="60" data-activity="${i}" data-key="name" value="${esc(a.name)}" aria-label="Activity ${i+1} name" required></td>${[['watts','Average watts','any','0.001'],['minHours','Minimum hours','0.5','0'],['targetHours','Desired hours','0.5','0.5'],['maxHours','Available hours','any','0.5']].map(([key,label,step,min])=>`<td><input type="number" data-activity="${i}" data-key="${key}" value="${a[key]}" min="${min}" ${key!=='watts'?'max="24"':''} step="${step}" aria-label="${esc(a.name)} ${label}" required></td>`).join('')}<td><button class="delete-activity" type="button" data-action="remove" data-index="${i}" aria-label="Remove ${esc(a.name)}">${icon('close')}</button></td></tr>`).join('')}</tbody></table></div><p class="metric-explanation">Minimum and desired hours must use 30-minute increments. Average watts are assumptions unless you have measured values. The fixed load must not repeat consumption already listed as an activity.</p><div class="form-actions"><button class="button button-primary" type="submit">${icon('shield')}Check essential budget</button><button type="button" class="button button-secondary" data-action="reset">Reset sample</button></div><div id="validation-result" role="status" aria-live="polite"></div><div class="section-divider"></div><div class="form-actions"><button type="button" class="button button-secondary" disabled aria-describedby="backend-note">Generate GA plan</button><small id="backend-note">Available after the GA backend is connected in Step 4.2.</small></div></form><aside class="info-card"><h3>${icon('leaf')}A useful starting point</h3><p>The sample profiles are synthetic. Replace their assumptions with your household's information when the working app is connected.</p><ul class="checklist"><li>${icon('check')}Minimum: hours you require each day.</li><li>${icon('check')}Desired: hours you would like if affordable.</li><li>${icon('check')}Available: the maximum time this method can be used.</li><li>${icon('check')}Fixed load: daily energy outside adjustable activities.</li></ul><p>Each activity has equal weight. Required hours are user-defined, not a medical or comfort standard.</p><p>Choosing another sample discards this temporary draft.</p></aside></div>`;
  }

  function draftStatus() {
    return state.dirty ? `<div class="draft-badge">${icon('info')}Edited configuration · saved results hidden until you reset. No GA has run.</div>` : '';
  }

  function readNumber(value) { return value.trim()==='' ? NaN : Number(value); }

  function markDirty() {
    state.dirty = true;
    const status = $('#draft-status');
    if(status) status.innerHTML = draftStatus();
    const result = $('#validation-result');
    if(result) result.innerHTML = '';
  }

  function checkDraft() {
    const d = state.draft, errors = [];
    if(!Number.isFinite(d.budget)||d.budget<0) errors.push('Enter a finite, nonnegative cycle budget.');
    if(!Number.isFinite(d.rate)||d.rate<=0) errors.push('The effective electricity rate must be greater than zero.');
    if(!Number.isInteger(d.days)||d.days<=0) errors.push('Billing-cycle days must be a positive whole number.');
    if(!Number.isFinite(d.fixedEnergy)||d.fixedEnergy<0) errors.push('Fixed daily energy must be finite and nonnegative.');
    if(d.activities.length===0) errors.push('Add at least one adjustable activity.');
    d.activities.forEach((a,i)=>{
      const label = a.name.trim() || `Activity ${i+1}`;
      if(!a.name.trim()) errors.push(`Activity ${i+1} needs a name.`);
      if(!Number.isFinite(a.watts)||a.watts<=0) errors.push(`${label}: average watts must be greater than zero.`);
      if(![a.minHours,a.targetHours,a.maxHours].every(Number.isFinite)) {errors.push(`${label}: enter all three duration values.`);return;}
      if(a.minHours<0 || a.targetHours<=0 || a.maxHours>24 || a.minHours>a.targetHours || a.targetHours>a.maxHours) errors.push(`${label}: use 0 ≤ minimum ≤ desired ≤ availability ≤ 24, with a positive desired duration.`);
      if(![a.minHours,a.targetHours].every(v=>Math.abs(v*2-Math.round(v*2))<1e-9)) errors.push(`${label}: minimum and desired hours must use half-hour increments.`);
    });
    const output = $('#validation-result');
    if(errors.length){output.innerHTML=`<div class="validation-result error"><h3>Please check these inputs</h3><ul>${errors.map(e=>`<li>${esc(e)}</li>`).join('')}</ul></div>`;return;}
    const eMin = d.fixedEnergy+d.activities.reduce((s,a)=>s+a.watts*a.minHours/1000,0);
    const minimumCost = d.days*d.rate*eMin;
    const allowance = d.budget/(d.days*d.rate);
    if(![eMin,minimumCost,allowance].every(Number.isFinite)){output.innerHTML='<div class="validation-result error"><h3>These values are too large to calculate reliably.</h3><p>Use finite household-scale values.</p></div>';return;}
    const shortfall = Math.max(0,minimumCost-d.budget);
    const affordable = shortfall<=1e-9;
    output.innerHTML=`<div class="validation-result ${affordable?'':'warning'}"><h3>${affordable?'The stated essential hours fit this budget.':'The stated essential hours exceed this budget.'}</h3><p>Essentials-only energy: <strong>${number(eMin,4)} kWh/day</strong>. Minimum cycle cost: <strong>${money(minimumCost)}</strong>.</p><p>${affordable?`Daily energy allowance: <strong>${number(allowance,4)} kWh/day</strong>.`:`Estimated additional budget needed: <strong>${shortfall<0.01?'less than ₱0.01':money(shortfall)}</strong>. Required hours have not been reduced.`}</p><p>This is the model's essential-budget check, not a new GA allocation.</p></div>`;
  }

  function adaptive() {
    const p = profile();
    const current = p.adaptations.find(a=>a.overrunPercent===state.overrun&&a.rateChangePercent===state.rateChange);
    const feasible = current.status==='FEASIBLE';
    const excess = Math.max(0,current.continueCost-current.budget);
    const filters = `<section class="panel"><div class="panel-heading"><div><h2>Try a saved midcycle example</h2><p class="panel-subtitle">Starts from the moderate plan · original seed 0 · update after 15 days</p></div>${pill('Archived scenario','','clock')}</div><div class="adaptive-filters"><label class="field" for="overrun"><span>Past spending above the planned first half</span><select id="overrun">${[0,10,20].map(v=>`<option value="${v}" ${v===state.overrun?'selected':''}>${v===0?'No overrun':`${v}% above plan`}</option>`).join('')}</select><small>Sets the already-incurred expense in this synthetic example.</small></label><label class="field" for="rate-change"><span>Rate change for the remaining days</span><select id="rate-change">${[-20,0,20].map(v=>`<option value="${v}" ${v===state.rateChange?'selected':''}>${v===0?'Unchanged':`${v>0?'+':''}${v}%`} · ${money(p.rate*(1+v/100))}/kWh</option>`).join('')}</select><small>Changes future cost only. Past spending stays fixed.</small></label></div></section>`;
    const settings = `<div class="saved-settings"><div class="setting"><span>Total cycle budget</span><strong>${money(current.budget)}</strong></div><div class="setting"><span>Already spent</span><strong id="incurred-value">${money(current.incurred)}</strong></div><div class="setting"><span>Days remaining</span><strong>${current.days} days</strong></div><div class="setting"><span>Future effective rate</span><strong>${money(current.rate)}/kWh</strong></div></div>`;
    const compare = `<div class="comparison-grid"><section class="comparison-card">${excess>1e-9?pill('Over budget','pill-amber','alert'):pill('Within budget')}<h3>Continue previous plan</h3><strong class="comparison-amount">${money(current.continueCost)}</strong><p>Projected total cycle cost, including past spending.</p><div class="comparison-row"><span>${excess>1e-9?'Projected overshoot':'Unspent budget'}</span><strong>${money(excess>1e-9?excess:current.budget-current.continueCost)}</strong></div><div class="comparison-row"><span>Activity fulfillment</span><strong>${percent(current.oldHafi)}</strong></div><div class="comparison-row"><span>Daily energy</span><strong>${number(current.oldEnergy,4)} kWh</strong></div></section><section class="comparison-card ${feasible?'recalculated':'unaffordable'}">${feasible?pill('Within budget'):pill('Essential shortfall','pill-amber','alert')}<h3>${feasible?'Recalculate remaining usage':'No affordable essential plan'}</h3><strong class="comparison-amount">${money(feasible?current.cost:current.shortfall)}</strong><p>${feasible?'Projected total cycle cost with the saved revised allocation.':'Additional budget needed for the remaining essential hours.'}</p>${feasible?`<div class="comparison-row"><span>Unspent budget</span><strong>${money(current.budget-current.cost)}</strong></div><div class="comparison-row"><span>Activity fulfillment</span><strong>${percent(current.hafi)}</strong></div><div class="comparison-row"><span>Daily energy</span><strong>${number(current.energy,4)} kWh</strong></div>`:`<div class="comparison-row"><span>Essentials-only cycle cost</span><strong>${money(current.budget+current.shortfall)}</strong></div><p class="metric-explanation">The essential-budget check detects this gap before GA runs. No below-minimum allocation is presented as a solution.</p>`}</section></div>`;
    const sameCost = feasible && Math.abs(current.continueCost-current.cost)<=1e-9;
    const equivalent = feasible && Math.abs(current.oldHafi-current.hafi)<=1e-9 && Math.abs(current.oldEnergy-current.energy)<=1e-9 && current.oldAllocationHours.some((h,i)=>h!==current.allocationHours[i]);
    const costExplanation = sameCost ? 'The two plans have the same projected cost and HAFI.' : current.cost>current.continueCost ? 'The revised plan spends more to fulfill additional activity hours within the same budget.' : 'The revised plan reduces projected spending to fit the updated allowance.';
    const result = feasible ? `<section class="panel plan-detail"><div class="panel-heading"><div><h2>How the daily hours change</h2><p class="panel-subtitle">All required minimum hours remain covered</p></div></div><div class="table-wrap"><table class="data-table"><thead><tr><th scope="col">Activity</th><th scope="col" class="number">Minimum</th><th scope="col" class="number">Previous plan</th><th scope="col" class="number">Recalculated</th><th scope="col" class="number">Desired</th></tr></thead><tbody>${p.activities.map((a,i)=>`<tr><td>${esc(a.name)}</td><td class="number">${hours(a.minHours)} h</td><td class="number">${hours(current.oldAllocationHours[i])} h</td><td class="number">${hours(current.allocationHours[i])} h</td><td class="number">${hours(a.targetHours)} h</td></tr>`).join('')}</tbody></table></div>${hafiExplanation(p,current)}<p class="metric-explanation">The two projections differ by ${money(Math.abs(current.continueCost-current.cost))}. ${costExplanation} This is a modeled comparison, not measured savings.</p>${equivalent?'<p class="metric-explanation">These are equivalent allocations under the model. Study and cooling can exchange hours here without changing HAFI or energy.</p>':''}</section>` : `<div class="panel-note">${icon('info')}<p>The shortfall is calculated from fixed daily load plus all required activity hours. A rate change applies only to the ${current.days} remaining days; the ${money(current.incurred)} already spent is not repriced.</p></div>`;
    return `${filters}${settings}${compare}<p class="metric-explanation">Essentials-only HAFI baseline: ${percent(p.hafiFloor)}. Each displayed HAFI includes this baseline.</p>${result}<p class="source-line">Source: ${sourceLink('phase1_results/allocations.jsonl','grouped seed-level allocations')} · ${sourceLink('docs/PHASE1_GAP_VALIDATION.md','combined-shock method and results')}. Saved examples are selected, not newly optimized.</p>`;
  }

  function research() {
    const p = profile();
    return `<section class="panel research-overview"><h2>Keep the research claims precise.</h2><p>These screens use three illustrative household profiles and archived simulation results. They demonstrate activity allocation within the study's model; they do not establish measured household savings.</p><ul class="research-list"><li><strong>Objective:</strong> maximize average normalized activity duration (HAFI), then prefer lower energy when HAFI ties.</li><li><strong>Protection:</strong> preserve entered minimum hours and report when the budget cannot afford them.</li><li><strong>Adaptation:</strong> recalculate with incurred spending, days remaining, and a prospective effective rate.</li></ul></section><div class="research-grid"><section class="research-card">${icon('chart')}<h2>Activity fulfillment & distribution</h2><p>For the ${esc(p.name.toLowerCase())} moderate scenario, GA HAFI is <strong>${percent(p.comparison.hafi)}</strong>; proportional rationing reaches <strong>${percent(p.comparison.baselineHafi)}</strong>. The proportional policy has a higher minimum discretionary fulfillment ratio in this comparison.</p><a class="text-link" href="${SOURCE}docs/PHASE1_GAP_VALIDATION.md" target="_blank" rel="noopener noreferrer">Read the comparison and trade-off</a></section><section class="research-card">${icon('shield')}<h2>Repair is part of the method</h2><p>Repair keeps candidate allocations within essential and financial constraints. The ablation isolates repair during evolution, while both arms share repaired initialization.</p><a class="text-link" href="${SOURCE}docs/FINAL_RESULTS.md" target="_blank" rel="noopener noreferrer">Read the GA contribution and ablation</a></section><section class="research-card">${icon('refresh')}<h2>Changing financial conditions</h2><p>Separate and combined spending and rate shocks test whether a revised plan stays affordable, or correctly reports an essential-budget shortfall.</p><a class="text-link" href="${SOURCE}docs/PHASE1_GAP_VALIDATION.md" target="_blank" rel="noopener noreferrer">Read the adaptive experiments</a></section><section class="research-card">${icon('info')}<h2>Assumptions stay visible</h2><p>Wattages, fixed loads, durations and the PHP 12/kWh starting rate are synthetic scenario inputs. The pilot uses one method per activity and a repeated daily plan.</p><a class="text-link" href="${SOURCE}docs/SOURCES_AND_ASSUMPTIONS.md" target="_blank" rel="noopener noreferrer">Read the sources and limitations</a></section></div><section class="panel plan-detail"><h2>What is connected in this step?</h2><p class="metric-explanation">Navigation, saved profile and scenario selection, household editing, and the essential-budget check are functional. GA execution, saving household records, and a full analytics dashboard are later steps.</p><p class="source-line">Data pinned to research commit ${`<a href="${REPO}/commit/${data.sourceCommit}" target="_blank" rel="noopener noreferrer">${data.sourceCommit.slice(0,7)}</a>`}. Fixture generated from repository CSV/JSONL files; source hashes are included in demo-data.js.</p></section>`;
  }

  function render() {
    const p = profile();
    const info = pages[state.page];
    $('#breadcrumb-page').textContent = info[0];
    $('#page-title').textContent = info[1];
    $('#page-description').textContent = info[2];
    $('#page-action').innerHTML = state.page==='overview'?'<a class="button button-primary" href="#plan">'+icon('sliders')+'View saved GA plan</a>':'';
    document.title = `${info[0]} · KuryenTipid`;
    document.querySelectorAll('.navigation a').forEach(link=>{
      if(link.dataset.page===state.page)link.setAttribute('aria-current','page'); else link.removeAttribute('aria-current');
    });
    $('#profile-options').innerHTML = data.profiles.map(item=>`<button type="button" class="profile-option" data-profile="${item.id}" aria-pressed="${item.id===state.profileId}">${esc(item.name.replace(' household',''))}</button>`).join('');
    $('#sample-id').textContent = `${p.id} · ${p.activities.length} activities`;
    const builders = {overview, household, plan:budgetPlan, adaptive, research};
    container.innerHTML = state.dirty&&['overview','plan','adaptive'].includes(state.page)?draftLocked():builders[state.page]();
  }

  document.addEventListener('click', event=>{
    if(event.target.closest('.skip-link')){event.preventDefault();$('#main-content').focus();return;}
    const loadPlan=event.target.closest('[data-load-plan]');
    if(loadPlan){resetDraft(loadPlan.dataset.loadPlan);}
    const sample = event.target.closest('[data-profile]');
    if(sample){state.profileId=sample.dataset.profile;resetDraft();render();$(`[data-profile="${state.profileId}"]`).focus();announce(`${profile().name} sample loaded. Temporary edits reset.`);return;}
    const action = event.target.closest('[data-action]');
    if(!action)return;
    if(action.dataset.action==='reset'){resetDraft();render();announce('Saved sample restored.');return;}
    if(action.dataset.action==='add'){
      state.draft.activities.push({id:`custom_${Date.now()}`,name:'New activity',device:'custom',watts:50,minHours:0,targetHours:1,maxHours:4});markDirty();render();const fields=document.querySelectorAll('.activity-name-input');fields[fields.length-1].focus();announce('Activity added to the draft.');return;
    }
    if(action.dataset.action==='remove'){state.draft.activities.splice(Number(action.dataset.index),1);markDirty();render();$('[data-action="add"]').focus();announce('Activity removed from the draft.');}
  });
  document.addEventListener('input', event=>{
    const input=event.target;
    if(input.matches('[data-field]')){state.draft[input.dataset.field]=readNumber(input.value);markDirty();}
    if(input.matches('[data-activity]')){const a=state.draft.activities[Number(input.dataset.activity)];a[input.dataset.key]=input.dataset.key==='name'?input.value:readNumber(input.value);markDirty();}
  });
  document.addEventListener('change',event=>{
    const id=event.target.id;
    if(id==='plan-type'){state.planType=event.target.value;render();$('#plan-type').focus();announce(`${planLabels[state.planType]} saved scenario loaded.`);}
    if(id==='overrun'||id==='rate-change'){if(id==='overrun')state.overrun=Number(event.target.value);else state.rateChange=Number(event.target.value);render();$(`#${id}`).focus();announce('Saved adaptive example updated.');}
  });
  document.addEventListener('submit',event=>{if(event.target.id==='household-form'){event.preventDefault();checkDraft();}});
  $('#about-button').addEventListener('click',()=>$('#about-dialog').showModal());
  $('#close-dialog').addEventListener('click',()=>$('#about-dialog').close());
  $('#dialog-done').addEventListener('click',()=>$('#about-dialog').close());
  function navigate() {const name=window.location.hash.slice(1);state.page=Object.hasOwn(pages,name)?name:'overview';render();}
  window.addEventListener('hashchange',()=>{navigate();$('#main-content').focus({preventScroll:true});window.scrollTo({top:0,behavior:'instant'});});
  resetDraft();navigate();
})();
