/* Phase 4.3: local saved work, research examples, and the preserved Python GA. */
(() => {
  'use strict';
  const data = window.KURYENTIPID_DEMO;
  const container = document.getElementById('page-content');
  if (!data || data.schemaVersion !== 1) {
    container.textContent = 'The saved research data could not load. Keep index.html, styles.css, api.js, app.js and demo-data.js in the same folder.';
    return;
  }
  const REPO = 'https://github.com/Michael-Andre-Novela/KuryenTipid';
  const SOURCE = `${REPO}/blob/${data.sourceCommit}/`;
  const pages = {
    overview: ['Overview', 'Your household, within budget.', 'Explore an everyday energy plan that keeps your essential activities covered.'],
    household: ['Household setup', 'Start with your everyday needs.', 'Set the budget, appliance power, and activity hours your household needs.'],
    plan: ['Budget plan', 'Make the most of your budget.', 'See how a saved Genetic Algorithm run allocates daily activity hours.'],
    adaptive: ['Adaptive recovery', 'When things change, your plan can too.', 'Compare continuing the old plan with a saved recalculation for the remaining days.'],
    saved: ['Saved work', 'Pick up where you left off.', 'Reopen your household settings and original calculation records.'],
    research: ['Research notes', 'A clear view of the evidence.', 'The model, assumptions, and archived experiments behind this interface.']
  };
  const planLabels = {full_desired: 'All desired hours affordable', moderate_constraint: 'Moderate budget', tight_constraint: 'Tight budget', essential_shortfall: 'Essential shortfall'};
  const state = {profileId: 'H01', page: 'overview', planType: 'moderate_constraint', overrun: 10, rateChange: 0, draft: null, dirty: false, mode:'samples', backend:'checking', busy:null, live:null, recovery:null, adaptiveDraft:null, error:null, errorOrigin:null, persistence:false, savedHousehold:null, householdName:'', householdChanged:false, saveBusy:false, saveMessage:'', liveRestored:false, openRecord:null, savedLoading:false, savedLoaded:false, savedError:null, households:[], householdTotal:0, householdOffset:0, records:[], recordTotal:0, recordOffset:0, savedFilterId:'', savedFilterName:''};
  const api = window.KuryenTipidApi.createClient();
  const requests = window.KuryenTipidApi.createRequestGate();
  const saveRequests = window.KuryenTipidApi.createRequestGate();
  const savedLists = window.KuryenTipidApi.createRequestGate();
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
    requests.invalidate();saveRequests.invalidate();
    state.saveBusy=false;state.savedHousehold=null;state.householdChanged=false;state.saveMessage='';state.liveRestored=false;
    state.busy = null;
    state.live = state.recovery = state.adaptiveDraft = state.error = null;
    state.mode = 'samples';
    const p = profile();
    state.householdName=p.name;state.draftSourceId=p.id;
    state.draftOrigin=null;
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
    const historical=state.page==='saved'&&state.openRecord;
    const inputLink=historical?'<button type="button" class="small-link saved-text-button" data-action="use-record-inputs">Use these inputs</button>':`<a class="small-link" href="#household" ${current.type==='live'?'':`data-load-plan="${current.type}"`}>View inputs</a>`;
    const origin = current.type==='live' ? `Calculated with Python GA · seed ${current.seed}` : `Saved allocation · ${planLabels[current.type]}`;
    return `<section class="panel"><div class="panel-heading"><div><h2>${esc(title)}</h2><p class="panel-subtitle">${origin}</p></div>${inputLink}</div>
      <div class="legend"><span><i></i>Allocated hours</span><span><i class="target"></i>Desired hours</span><span><i class="minimum"></i>Required minimum</span></div>
      ${p.activities.map((activity, index) => {
        const allocated = current.allocationHours[index];
        const target = activity.targetHours;
        const device = activity.device && activity.device !== 'custom' ? activity.device : 'Unnamed appliance';
        return `<details class="activity-category">
          <summary class="activity-row">
            <span class="activity-symbol ${esc(activity.id)}">${icon(activityIcon(activity.id))}</span>
            <span class="activity-info"><strong>${esc(activity.name)}</strong><span><strong>${hours(allocated)} h</strong> / ${hours(target)} h desired</span></span>
            <span class="activity-chevron" aria-hidden="true"></span>
            <span class="activity-progress">
              <span class="activity-track" aria-hidden="true"><span class="activity-fill" style="width:${allocated/target*100}%"></span>${activity.minHours>0?`<span class="minimum-marker" style="left:${activity.minHours/target*100}%"></span>`:''}</span>
              <span class="activity-meta"><span>${activity.minHours>0?`${hours(activity.minHours)} h minimum met`:'No required minimum'}</span><span>${number(allocated/target*100,0)}% of target</span></span>
            </span>
          </summary>
          <div class="activity-appliances">
            ${allocated > 0 ? `<ul><li><strong>${esc(device)}</strong><span>${hours(allocated)} h/day · ${number(activity.watts,0)} W</span></li></ul>` : '<p>No appliance hours allocated.</p>'}
          </div>
        </details>`;
      }).join('')}
      <div class="panel-note">${icon('clock')}<p>These are hours per day, repeated across the period. The plan does not assign clock times.</p></div>
    </section>`;
  }

  function budgetPanel(p, current) {
    const fixedCost = p.fixedEnergy * current.days * current.rate;
    const adjustableCost = current.cost - current.incurred - fixedCost;
    const unused = current.budget - current.cost;
    const fixedAngle = current.budget>0 ? fixedCost/current.budget*360 : 0;
    const usedAngle = current.budget>0 ? current.cost/current.budget*360 : 0;
    return `<section class="panel budget-panel"><div class="panel-heading"><div><h2>Where the budget goes</h2><p class="panel-subtitle">${number(current.energy,3)} kWh per day · ${money(current.rate)}/kWh</p></div></div>
      <div class="budget-ring" style="background:conic-gradient(var(--green) 0deg ${fixedAngle}deg,#a4c96c ${fixedAngle}deg ${usedAngle}deg,var(--track) ${usedAngle}deg 360deg)" role="img" aria-label="Fixed load ${money(fixedCost)}, adjustable activities ${money(adjustableCost)}, unspent budget ${money(unused)}"><div class="ring-label"><small>Projected cost</small><strong>${money(current.cost)}</strong><span>within ${money(current.budget)}</span></div></div>
      <div class="budget-breakdown"><details class="activity-category fixed-cost-details"><summary class="cost-row"><span><i></i>Fixed load</span><strong>${money(fixedCost)}</strong><span class="activity-chevron" aria-hidden="true"></span></summary><div class="activity-appliances"><p>${number(p.fixedEnergy,3)} kWh/day · ${p.fixedEnergy ? 'Appliances were entered as a combined total.' : 'No fixed electricity use entered.'}</p></div></details><div class="cost-row"><span><i class="adjustable"></i>Activities</span><strong>${money(adjustableCost)}</strong></div><div class="cost-row"><span><i class="unspent"></i>Unspent</span><strong>${money(unused)}</strong></div><div class="cost-row total"><span>Cycle budget</span><strong>${money(current.budget)}</strong></div></div><p class="budget-foot">Fixed load is included in cost and excluded from HAFI.</p></section>`;
  }

  function hafiExplanation(p, current) {
    const normalized = p.hafiFloor < 1 ? (current.hafi-p.hafiFloor)/(1-p.hafiFloor) : null;
    return `<details class="details"><summary>How should I read the HAFI score?</summary><p>HAFI is the average of each activity's allocated hours divided by its desired hours. Every activity has equal weight. The required minimum hours already account for ${percent(p.hafiFloor)}; this plan reaches ${percent(current.hafi)}.</p>${normalized!==null?`<p>Normalized progress above the essentials-only baseline is ${percent(normalized)}. This is a rescaling of HAFI, not a different optimization objective.</p>`:''}<p>Equal weighting can favor completing a shorter activity before adding more hours to another. Required minimums remain protected. HAFI measures duration fulfillment, not comfort, satisfaction, or electricity savings.</p></details>`;
  }

  function overview() {
    if(state.mode==='live') return liveOverview();
    const p = profile(), current = plan('moderate_constraint');
    return `${stats(p,current)}<div class="overview-grid">${activityChart(p,current)}${budgetPanel(p,current)}</div>
      <section class="focus-banner">${icon('refresh')}<div><h3>Spending changed halfway through the month?</h3><p>See how a new plan can fit the remaining budget, including a change in electricity rate.</p></div><a class="button button-secondary" href="#adaptive">Explore recovery</a></section>
      ${hafiExplanation(p,current)}<p class="source-line">Saved sample: ${esc(current.scenarioId)} · seed ${current.seed} · ${sourceLink('results/ga_independent_runs.csv','View the archived run')}</p>`;
  }

  function shortfallCard(current, p) {
    const minimumCost = current.incurred + current.days * current.rate * p.energyMin;
    return `<section class="shortfall-card">${icon('alert')}<div><h2>The budget cannot cover the required minimums.</h2><p>Even the essentials-only allocation exceeds this budget. The system reports the gap and keeps your required hours intact.</p><div class="shortfall-amount">${current.shortfall>0&&current.shortfall<0.01?'Less than ₱0.01':money(current.shortfall)}<small>Additional budget needed under these assumptions</small></div><p class="no-margin">Minimum projected cycle cost: <strong>${money(minimumCost)}</strong> · Budget: <strong>${money(current.budget)}</strong>. No GA plan was generated for this case.</p></div></section>`;
  }

  function budgetPlan() {
    if(state.mode==='live') return livePlanView();
    const p = profile(), current = plan();
    const choices = `<div class="scenario-bar"><label class="field" for="plan-type"><span>Saved budget scenario</span><select id="plan-type">${Object.entries(planLabels).map(([key,value])=>`<option value="${key}" ${key===state.planType?'selected':''}>${value}</option>`).join('')}</select></label><p>Choose an archived scenario. Each has its own tested budget; this control does not launch a new optimization.</p></div>`;
    if (current.status !== 'FEASIBLE') return `${choices}${shortfallCard(current,p)}<section class="panel"><h2>Review your requirements</h2><p class="metric-explanation">You can review the budget or edit your stated activity needs. Essential requirements are never silently reduced to make a plan appear affordable.</p><a class="button button-secondary" href="#household" data-load-plan="${current.type}">Review household inputs</a></section><p class="source-line">${sourceLink('results/scenarios.csv','Source: archived analytical feasibility checks')}</p>`;
    return `${choices}${stats(p,current)}${activityChart(p,current,'Daily hours in the saved plan')}<section class="panel plan-detail"><div class="panel-heading"><div><h2>Plan details</h2><p class="panel-subtitle">Average power assumptions · half-hour decision increments</p></div>${pill('All required minimums met')}</div><div class="table-wrap"><table class="data-table"><thead><tr><th scope="col">Activity</th><th scope="col" class="number">Minimum</th><th scope="col" class="number">Allocated</th><th scope="col" class="number">Desired</th><th scope="col" class="number">kWh/day</th></tr></thead><tbody>${p.activities.map((a,i)=>`<tr><td>${esc(a.name)}</td><td class="number">${hours(a.minHours)} h</td><td class="number">${hours(current.allocationHours[i])} h</td><td class="number">${hours(a.targetHours)} h</td><td class="number">${number(a.watts*current.allocationHours[i]/1000,4)}</td></tr>`).join('')}<tr><td>Fixed load</td><td colspan="3">Outside the activity-duration objective</td><td class="number">${number(p.fixedEnergy,4)}</td></tr></tbody></table></div>${hafiExplanation(p,current)}</section>
      <section class="panel plan-detail"><div class="panel-heading"><div><h2>What did this GA run contribute?</h2><p class="panel-subtitle">Recorded diagnostics for seed ${current.seed} · no simulated convergence curve</p></div></div><div class="diagnostic-grid"><div class="diagnostic">Initial population best<strong>${percent(current.initialHafi)}</strong><small>Before evolution</small></div><div class="diagnostic">Repair-only reference<strong>${percent(current.repairOnlyHafi)}</strong><small>All-desired vector after repair</small></div><div class="diagnostic">Final HAFI<strong>${percent(current.hafi)}</strong><small>First reached in generation ${current.firstGeneration}</small></div></div><p class="metric-explanation">Initialization and repair can already produce strong solutions. A matching initial and final score means evolution did not improve HAFI in this particular run.</p><p class="source-line">${sourceLink('results/ga_independent_runs.csv',`Archived record: ${current.scenarioId}, seed ${current.seed}`)}</p></section>`;
  }

  function draftLocked() {
    return `<section class="empty-state">${icon('sliders')}<h2>These household inputs need a new calculation.</h2><p>Saved results are hidden because your inputs changed. Generate a new plan from Household setup. Saved examples remain hidden until you reset; outdated calculations are never shown for edited inputs.</p><div class="form-actions"><a href="#household" class="button button-primary">Return to household setup</a><button type="button" class="button button-secondary" data-action="reset">Reset to saved sample</button></div></section>`;
  }

  function field(label, key, unit, step='0.01', min='0') {
    return `<label class="field"><span>${esc(label)}</span><input type="number" data-field="${key}" value="${state.draft[key]}" min="${min}" step="${step}" required><small>${esc(unit)}</small></label>`;
  }

  function household() {
    const d = state.draft;
    return `<div id="draft-status">${draftStatus()}</div>${householdSavePanel()}<div class="form-columns"><form id="household-form" class="panel" novalidate><div class="panel-heading"><div><h2>Household essentials</h2><p class="panel-subtitle">${state.draftOrigin?esc(state.draftOrigin):`Starting example: ${planLabels[state.draftScenario]}`}. Save a named household to reopen these settings later.</p></div></div><div class="form-grid">${field('Billing-cycle budget','budget','PHP for this whole cycle')}${field('Effective electricity rate','rate','PHP/kWh · applied uniformly','0.0001','0.0001')}${field('Billing-cycle days','days','Whole days for this fresh plan','1','1')}${field('Fixed daily energy','fixedEnergy','kWh/day · include only loads outside the activities below','0.001')}</div><hr class="section-divider"><div class="section-heading"><div><h2>Everyday activities</h2><p class="panel-subtitle">Daily durations in hours · minimum ≤ desired ≤ availability</p></div><button type="button" class="button button-secondary" data-action="add">${icon('plus')}Add activity</button></div><div class="table-wrap"><table class="data-table edit-table"><thead><tr><th scope="col">Activity</th><th scope="col">Appliance</th><th scope="col">Average watts</th><th scope="col">Minimum h</th><th scope="col">Desired h</th><th scope="col">Available h</th><th scope="col"><span class="sr-only">Remove</span></th></tr></thead><tbody>${d.activities.map((a,i)=>`<tr><td><input class="activity-name-input" type="text" maxlength="60" data-activity="${i}" data-key="name" value="${esc(a.name)}" aria-label="Activity ${i+1} name" required></td><td><input class="activity-name-input" type="text" maxlength="60" data-activity="${i}" data-key="device" value="${esc(a.device === 'custom' ? '' : a.device || '')}" aria-label="Appliance for activity ${i+1}"></td>${[['watts','Average watts','any','0.001'],['minHours','Minimum hours','0.5','0'],['targetHours','Desired hours','0.5','0.5'],['maxHours','Available hours','any','0.5']].map(([key,label,step,min])=>`<td><input type="number" data-activity="${i}" data-key="${key}" value="${a[key]}" min="${min}" ${key!=='watts'?'max="24"':''} step="${step}" aria-label="${esc(a.name)} ${label}" required></td>`).join('')}<td><button class="delete-activity" type="button" data-action="remove" data-index="${i}" aria-label="Remove ${esc(a.name)}">${icon('close')}</button></td></tr>`).join('')}</tbody></table></div><p class="metric-explanation">Minimum and desired hours must use 30-minute increments. Average watts are assumptions unless you have measured values. The fixed load must not repeat consumption already listed as an activity.</p><div class="form-actions"><button class="button button-primary" type="submit">${icon('shield')}Check essential budget</button><button type="button" class="button button-secondary" data-action="reset">Reset sample</button></div><div id="validation-result" role="status" aria-live="polite"></div><div class="section-divider"></div><div class="form-actions"><button type="button" id="generate-plan" data-action="generate" class="button button-primary" ${state.backend!=='online'||state.busy?'disabled':''} aria-describedby="backend-note">${state.busy==='plan'?'Calculating…':'Generate GA plan'}</button><small id="backend-note">${state.backend==='online'?'Runs the preserved Python GA with seed 0.':'Start python app.py and open http://localhost:8000 to calculate.'}</small></div><div id="live-feedback" role="status" aria-live="polite">${errorMarkup()}</div></form><aside class="info-card"><h3>${icon('leaf')}A useful starting point</h3><p>The sample profiles are synthetic. You can replace these assumptions with your household's information before generating a plan.</p><ul class="checklist"><li>${icon('check')}Minimum: hours you require each day.</li><li>${icon('check')}Desired: hours you would like if affordable.</li><li>${icon('check')}Available: the maximum time this method can be used.</li><li>${icon('check')}Fixed load: daily energy outside adjustable activities.</li></ul><p>Each activity has equal weight. Required hours are user-defined, not a medical or comfort standard.</p><p>Choosing another sample discards this temporary draft.</p></aside></div>`;
  }

  function draftStatus() {
    return state.dirty ? `<div class="draft-badge">${icon('info')}Current configuration · generate a new plan to see results for these inputs.</div>` : '';
  }

  function readNumber(value) { return value.trim()==='' ? NaN : Number(value); }

  function markDirty() {
    requests.invalidate();saveRequests.invalidate();
    state.saveBusy=false;state.householdChanged=true;state.saveMessage='';state.liveRestored=false;
    state.busy = null;
    state.live = state.recovery = state.adaptiveDraft = state.error = null;
    state.dirty = true;
    const status = $('#draft-status');
    if(status) status.innerHTML = draftStatus();
    const result = $('#validation-result');
    if(result) result.innerHTML = '';
    const feedback = $('#live-feedback');
    if(feedback) feedback.innerHTML = '';
    const saveFeedback=$('#save-feedback');if(saveFeedback)saveFeedback.innerHTML='';
    updateConnectionUI();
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
    if(state.mode==='live') return liveAdaptive();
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
    return `<section class="panel research-overview"><h2>Keep the research claims precise.</h2><p>The archived examples use three illustrative household profiles and saved simulation results. They demonstrate activity allocation within the study's model; they do not establish measured household savings.</p><ul class="research-list"><li><strong>Objective:</strong> maximize average normalized activity duration (HAFI), then prefer lower energy when HAFI ties.</li><li><strong>Protection:</strong> preserve entered minimum hours and report when the budget cannot afford them.</li><li><strong>Adaptation:</strong> recalculate with incurred spending, days remaining, and a prospective effective rate.</li></ul></section><div class="research-grid"><section class="research-card">${icon('chart')}<h2>Activity fulfillment & distribution</h2><p>For the ${esc(p.name.toLowerCase())} moderate scenario, GA HAFI is <strong>${percent(p.comparison.hafi)}</strong>; proportional rationing reaches <strong>${percent(p.comparison.baselineHafi)}</strong>. The proportional policy has a higher minimum discretionary fulfillment ratio in this comparison.</p><a class="text-link" href="${SOURCE}docs/PHASE1_GAP_VALIDATION.md" target="_blank" rel="noopener noreferrer">Read the comparison and trade-off</a></section><section class="research-card">${icon('shield')}<h2>Repair is part of the method</h2><p>Repair keeps candidate allocations within essential and financial constraints. The ablation isolates repair during evolution, while both arms share repaired initialization.</p><a class="text-link" href="${SOURCE}docs/FINAL_RESULTS.md" target="_blank" rel="noopener noreferrer">Read the GA contribution and ablation</a></section><section class="research-card">${icon('refresh')}<h2>Changing financial conditions</h2><p>Separate and combined spending and rate shocks test whether a revised plan stays affordable, or correctly reports an essential-budget shortfall.</p><a class="text-link" href="${SOURCE}docs/PHASE1_GAP_VALIDATION.md" target="_blank" rel="noopener noreferrer">Read the adaptive experiments</a></section><section class="research-card">${icon('info')}<h2>Assumptions stay visible</h2><p>Wattages, fixed loads, durations and the PHP 12/kWh starting rate are synthetic scenario inputs. The pilot uses one method per activity and a repeated daily plan.</p><a class="text-link" href="${SOURCE}docs/SOURCES_AND_ASSUMPTIONS.md" target="_blank" rel="noopener noreferrer">Read the sources and limitations</a></section></div><section class="panel plan-detail"><h2>What is connected in this step?</h2><p class="metric-explanation">Navigation, saved profile and scenario selection, household editing, and the essential-budget check are functional. When the Python API is connected, Household setup generates new GA plans, and Adaptive recovery compares continued usage with a new calculation. Named household settings and original calculation records can be reopened in Saved work. A full analytics dashboard remains a later step.</p><p class="source-line">Data pinned to research commit ${`<a href="${REPO}/commit/${data.sourceCommit}" target="_blank" rel="noopener noreferrer">${data.sourceCommit.slice(0,7)}</a>`}. Fixture generated from repository CSV/JSONL files; source hashes are included in demo-data.js.</p></section>`;
  }

  function errorMarkup(origin = 'plan') {
    if(!state.error||state.errorOrigin!==origin) return '';
    const labels={budget:'Cycle budget',incurred:'Already spent',days:'Days',billingDays:'Billing-cycle days',rate:'Electricity rate',fixedEnergy:'Fixed daily energy',activities:'Activities',watts:'Average watts',minHours:'Minimum hours',targetHours:'Desired hours',maxHours:'Available hours',name:'Activity name',seed:'GA seed'};
    function fieldName(field) {
      if(field==='name')return 'Household name';
      field=field.replace(/^configuration\./,'');
      const match=/^activities\[(\d+)\](?:\.(\w+))?$/.exec(field);
      if(match) return `${state.draft.activities[Number(match[1])]?.name||'Activity'}${match[2]?` · ${labels[match[2]]||match[2]}`:''}`;
      return labels[field]||field;
    }
    return `<div class="validation-result error"><h3>${state.error.fields?.length?'Please check these inputs.':esc(state.error.message)}</h3>${state.error.fields?.length?`<ul>${state.error.fields.map(f=>`<li><strong>${esc(fieldName(f.field))}:</strong> ${esc(f.message)}</li>`).join('')}</ul>`:''}<p>${origin==='save'?'Your draft has been kept. No household save was confirmed.':'Your inputs have been kept. No new plan was accepted.'}</p></div>`;
  }

  function updateConnectionUI() {
    const connected=state.backend==='online';
    const current=state.mode==='live'&&state.live&&!state.dirty;
    $('.preview-pill').textContent=connected?'Python GA connected':state.backend==='checking'?'Checking API…':'Saved examples only';
    let notice='<strong>Saved research examples.</strong> These archived results use synthetic household assumptions.';
    if(state.dirty)notice='<strong>Household draft.</strong> Generate a new plan for the edited inputs.';
    else if(current){
      const result=state.page==='adaptive'?(state.recovery||(state.live.status==='ESSENTIAL_SHORTFALL'?state.live:null)):state.live;
      notice=result?.status==='ESSENTIAL_SHORTFALL'?'<strong>Essential-budget check.</strong> The submitted budget cannot afford the stated minimums; GA was not run.':'<strong>New calculation.</strong> Results below came from the Python GA using the submitted inputs.';
      if(state.page==='household')notice='<strong>Your household inputs.</strong> These are the inputs used for your calculated plan. Editing them clears its results.';
      if(state.page==='adaptive'&&!state.recovery&&state.live.status==='FEASIBLE')notice='<strong>Starting plan available.</strong> Submit your remaining-cycle conditions to calculate a comparison.';
    }
    if(state.page==='household'&&!state.dirty)notice=state.live?'<strong>Your household inputs.</strong> Editing these inputs clears your calculated results.':'<strong>Household inputs.</strong> Review the selected synthetic sample or enter your own assumptions.';
    if(state.busy)notice='<strong>Calculation in progress.</strong> The submitted inputs are being checked by the Python API.';
    if(state.liveRestored&&current&&['overview','plan'].includes(state.page))notice='<strong>Reopened calculation.</strong> This is the stored original result; the algorithm was not rerun.';
    if(state.page==='research')notice='<strong>Archived research evidence.</strong> This page describes the saved experiments and synthetic profiles, independently of your calculated plan.';
    if(state.page==='saved')notice='<strong>Saved on this computer.</strong> Household settings can be updated. Earlier calculation records keep their original inputs and results.';
    $('#result-footnote').textContent=state.page==='saved'?'Saved locally · Model estimates in PHP':state.page==='household'?'Planning inputs · PHP':state.mode==='live'&&state.page!=='research'?'Model estimates · PHP':'Synthetic data · Estimates in PHP';
    $('#mode-notice').innerHTML=icon('info')+`<p>${notice} ${connected?(state.persistence?'Accepted calculations are saved locally. Unsaved edits are temporary.':'This server does not provide saved-work storage.'):'For live calculations, run python app.py and open http://localhost:8000.'}</p>`;
    const v3Dashboard = state.page === 'overview' && new URLSearchParams(window.location.search).get('planner') === 'v3';
    $('#mode-notice').hidden = v3Dashboard;
    if (v3Dashboard) $('#result-footnote').textContent = 'Saved in this browser · Model estimates in PHP';
    $('#run-mode-bar').hidden = v3Dashboard || ['research','saved'].includes(state.page);
    $('#run-mode-bar').innerHTML=`<div class="run-mode-bar"><div class="mode-options" role="group" aria-label="Result source"><button type="button" data-action="samples" aria-pressed="${state.mode==='samples'&&!state.dirty}">${state.dirty?'Reset to saved examples':'Saved examples'}</button><button type="button" data-action="live" aria-pressed="${Boolean(current)}" ${state.live?'':'disabled'}>My calculated plan</button></div>${connected?'<a href="#household" class="button button-quiet">Edit household inputs</a>':'<button type="button" class="button button-quiet" data-action="retry">Retry connection</button>'}</div>`;
    const generate=$('#generate-plan');
    if(generate){generate.disabled=!connected||Boolean(state.busy)||state.saveBusy;generate.textContent=state.busy==='plan'?'Calculating…':'Generate GA plan';}
    const note=$('#backend-note');
    if(note)note.textContent=connected?'Runs the preserved Python GA with seed 0.':'Start python app.py and open http://localhost:8000 to calculate.';
    const recalculate=$('#recalculate-plan');
    if(recalculate){recalculate.disabled=!connected||Boolean(state.busy);recalculate.textContent=state.busy==='recalculate'?'Recalculating…':'Recalculate remaining usage';}
    const save=$('#save-household'),copy=$('#save-household-copy');
    if(save){save.disabled=!connected||!state.persistence||Boolean(state.busy)||state.saveBusy;save.textContent=state.saveBusy?'Saving…':state.savedHousehold?'Update saved household':'Save household';}
    if(copy)copy.disabled=!connected||!state.persistence||Boolean(state.busy)||state.saveBusy;
    const saveStatus=$('#household-save-status');
    if(saveStatus)saveStatus.textContent=!state.persistence?'Saved work requires the current Python app.':state.savedHousehold?`${state.savedHousehold.name} · ${state.householdChanged?'Unsaved changes after':'Saved'} version ${state.savedHousehold.version}.`:'This household has not been saved as named settings yet.';
  }

  async function connectBackend() {
    if(window.location.protocol==='file:'){state.backend='offline';updateConnectionUI();return;}
    state.backend='checking';updateConnectionUI();
    try{const health=await api.health();state.backend='online';state.persistence=health.persistence?.enabled===true;}
    catch(_){state.backend='offline';state.persistence=false;}
    updateConnectionUI();
    if(state.page==='saved')loadSavedWork();
  }

  async function generatePlan() {
    if(state.backend!=='online'||state.busy||state.saveBusy)return;
    const token=requests.begin();
    const p=profile();
    // Copy input state: later edits cannot mutate the submitted request.
    const payload={...householdPayload(),savedHouseholdId:state.savedHousehold?.id||null};
    state.busy='plan';state.error=null;state.live=state.recovery=null;
    updateConnectionUI();
    if($('#live-feedback'))$('#live-feedback').innerHTML='<p class="metric-explanation">Running the Genetic Algorithm and checking the returned plan…</p>';
    try{
      const result=await api.plan(payload,{signal:token.signal});
      if(!token.isCurrent())return;
      state.live=result;state.liveRestored=false;state.dirty=false;state.mode='live';state.savedLoaded=false;
      state.adaptiveDraft={budget:result.input.budget,incurred:0,days:result.input.billingDays,rate:result.input.rate};
      state.busy=null;state.page='plan';render();
      if(window.location.hash!=='#plan')window.location.hash='plan';
      announce(result.status==='FEASIBLE'?'A new GA plan has been calculated.':'The essential-budget check found a shortfall.');
    }catch(error){
      if(!token.isCurrent())return;
      state.busy=null;state.error=error;state.errorOrigin='plan';
      if(['NETWORK_ERROR','TIMEOUT'].includes(error.code))state.backend='offline';
      render();announce('Calculation was not accepted. Check the displayed message.');
    }
  }

  function liveIntro(result) {
    const historical=state.page==='saved'||(state.liveRestored&&result.record?.id===state.live?.record?.id),record=result.record;
    return `<div class="calculated-banner"><div>${pill(historical?'Saved calculation':record?'Calculated and saved':'New calculation','',historical?'clock':'bolt')}<strong>${historical?'Original calculation, reopened without rerunning GA':'Computed from your submitted household inputs'}</strong><p>Seed ${result.plan.seed} · ${result.provenance.gaSettings.population} candidates · ${result.provenance.gaSettings.generations} generations${result.status==='ESSENTIAL_SHORTFALL'?' configured; GA skipped after the essential precheck':''}</p>${record?`<p>Saved ${esc(dateText(record.createdAt))}${record.householdName?` · ${esc(record.householdName)}`:''}</p>`:''}</div><div class="audit-download"><button class="button button-secondary" type="button" data-action="download">Download audit JSON</button><p class="metric-explanation" data-export-status role="status" aria-live="polite"></p></div></div>`;
  }

  function auditDetails(result) {
    const v=result.provenance;
    return `<details class="details"><summary>Calculation and audit details</summary><p>Engine: <code>${esc(v.engineFile)}</code> · Python ${esc(v.pythonVersion)} · seed ${result.plan.seed}. Request time: ${number(v.elapsedMs,1)} ms, including validation and the repair-only diagnostic.</p><p>Engine SHA-256: <code class="hash-text">${esc(v.engineSha256)}</code></p><p>Input SHA-256: <code class="hash-text">${esc(v.requestSha256)}</code></p>${result.record?`<p>Saved record: <code class="hash-text">${esc(result.record.id)}</code>. Original payload SHA-256: <code class="hash-text">${esc(result.record.resultSha256)}</code>. This checks stored content; it is not an authentication signature.</p>`:''}<p>The download contains normalized inputs, the allocation or shortfall, checks, and provenance. A feasible result is a GA solution; no global-optimality claim is made for custom inputs. Currency is rounded on screen; the audit record keeps the calculated values.</p></details>`;
  }

  function liveOverview() {
    if(!state.live)return draftLocked();
    const result=state.live,p=result.profile,current=result.plan;
    if(result.status!=='FEASIBLE')return liveIntro(result)+shortfallCard(current,p)+auditDetails(result);
    return `${liveIntro(result)}${stats(p,current)}<div class="overview-grid">${activityChart(p,current,'Calculated daily activity plan')}${budgetPanel(p,current)}</div><section class="focus-banner">${icon('refresh')}<div><h3>Update your remaining-cycle plan</h3><p>Use this calculated allocation as the previous plan when spending or the future rate changes.</p></div><a class="button button-secondary" href="#adaptive">Update remaining usage</a></section>${hafiExplanation(p,current)}${auditDetails(result)}`;
  }

  function livePlanView(result=state.live) {
    if(!result)return draftLocked();
    const p=result.profile,current=result.plan;
    const historical=state.page==='saved'&&state.openRecord;
    if(result.status!=='FEASIBLE')return `${liveIntro(result)}${shortfallCard(current,p)}${historical?'':'<a class="button button-secondary" href="#household">Review household inputs</a>'}${auditDetails(result)}`;
    return `${liveIntro(result)}${stats(p,current)}${activityChart(p,current,'Calculated daily activity plan')}<section class="panel plan-detail"><div class="panel-heading"><div><h2>Recorded diagnostics from this run</h2><p class="panel-subtitle">Actual GA output · initialization and repair remain part of the method</p></div></div><div class="diagnostic-grid"><div class="diagnostic">Initial population best<strong>${percent(current.initialHafi)}</strong><small>Before evolution</small></div><div class="diagnostic">Repair-only reference<strong>${percent(current.repairOnlyHafi)}</strong><small>Desired vector after repair</small></div><div class="diagnostic">Final HAFI<strong>${percent(current.hafi)}</strong><small>First reached in generation ${current.firstGeneration}</small></div></div>${hafiExplanation(p,current)}${auditDetails(result)}</section>${historical?'':`<section class="focus-banner">${icon('refresh')}<div><h3>Use this plan as your starting point.</h3><p>Enter actual incurred expense, remaining days, and a prospective rate in Adaptive recovery.</p></div><a class="button button-secondary" href="#adaptive">Update remaining usage</a></section>`}`;
  }

  function liveAdaptive() {
    if(!state.live||state.live.status!=='FEASIBLE')return `<section class="empty-state">${icon('refresh')}<h2>A feasible starting plan is needed.</h2><p>Generate an affordable plan in Household setup before comparing continued usage with a recalculation.</p><a class="button button-primary" href="#household">Review household inputs</a></section>`;
    const d=state.adaptiveDraft,base=state.live;
    const input=(label,key,unit,step,min)=>`<label class="field"><span>${esc(label)}</span><input type="number" data-adaptive="${key}" value="${d[key]}" min="${min}" ${key==='days'?`max="${base.input.billingDays}"`:''} step="${step}" required><small>${esc(unit)}</small></label>`;
    return `<form id="adaptive-form" class="panel" novalidate><div class="panel-heading"><div><h2>Update your remaining-cycle conditions</h2><p class="panel-subtitle">Uses your calculated allocation as the previous plan · original seed ${base.plan.seed}</p></div>${pill('Your calculated plan','','refresh')}</div><p class="live-form-note">Enter recorded spending and the days left in this billing cycle. The future rate applies to remaining usage only; it does not reprice money already spent.</p><div class="adaptive-live-grid">${input('Total cycle budget','budget','PHP for the whole cycle','0.01','0')}${input('Already spent','incurred','PHP incurred so far','0.01','0')}${input('Days remaining','days',`Whole days · at most ${base.input.billingDays}`,'1','1')}${input('Future effective rate','rate','PHP/kWh for remaining days','0.0001','0.0001')}</div><div class="form-actions"><button class="button button-primary" type="submit" id="recalculate-plan" ${state.backend!=='online'||state.busy?'disabled':''}>${state.busy==='recalculate'?'Recalculating…':'Recalculate remaining usage'}</button><a href="#plan" class="button button-secondary">View starting plan</a></div><p class="update-hint">Each update is compared with the same starting allocation. Enter actual incurred expense; the app does not infer spending history from the old plan.</p><div id="adaptive-feedback" role="status" aria-live="polite">${errorMarkup("recalculate")}</div></form><div id="adaptive-output" aria-live="polite">${state.recovery?liveRecoveryResult(state.recovery):adaptiveEmpty()}</div>`;
  }

  function adaptiveEmpty() {
    return `<div class="panel-note">${icon('info')}<p>Submit the update to compare projected cycle costs and daily hours. Any prior comparison is cleared when these inputs change.</p></div>`;
  }

  function markAdaptiveDirty() {
    requests.invalidate();state.busy=null;state.recovery=null;state.error=null;
    const feedback=$('#adaptive-feedback');if(feedback)feedback.innerHTML='';
    const output=$('#adaptive-output');if(output)output.innerHTML=adaptiveEmpty();
    updateConnectionUI();
  }

  async function recalculatePlan() {
    if(state.backend!=='online'||state.busy||state.live?.status!=='FEASIBLE')return;
    const token=requests.begin();
    const payload=JSON.parse(JSON.stringify({...state.live.input,...state.adaptiveDraft,previousAllocationHours:state.live.plan.allocationHours,seed:10000,savedHouseholdId:state.live.record?.savedHouseholdId||null,previousRecordId:state.live.record?.id||null}));
    state.busy='recalculate';state.error=null;state.recovery=null;
    updateConnectionUI();
    if($('#adaptive-feedback'))$('#adaptive-feedback').innerHTML='<p class="pending-indicator">Checking essential affordability and recalculating remaining usage…</p>';
    if($('#adaptive-output'))$('#adaptive-output').innerHTML='';
    try{
      const result=await api.recalculate(payload,{signal:token.signal});
      if(!token.isCurrent())return;
      state.recovery=result;state.savedLoaded=false;state.busy=null;render();
      announce(result.status==='FEASIBLE'?'The remaining-cycle plan is ready.':'The updated conditions cannot cover the stated essential hours.');
    }catch(error){
      if(!token.isCurrent())return;
      state.busy=null;state.error=error;state.errorOrigin='recalculate';
      if(['NETWORK_ERROR','TIMEOUT'].includes(error.code))state.backend='offline';
      render();announce('Recalculation was not accepted. Check the displayed message.');
    }
  }

  function liveRecoveryResult(result) {
    const p=result.profile,current=result.plan,previous=result.comparison,feasible=result.status==='FEASIBLE';
    const excess=previous.continueCost-current.budget;
    const shortfallText=current.shortfall>0&&current.shortfall<0.01?'Less than ₱0.01':money(current.shortfall);
    const settings=`<div class="saved-settings"><div class="setting"><span>Submitted cycle budget</span><strong>${money(current.budget)}</strong></div><div class="setting"><span>Already spent</span><strong>${money(current.incurred)}</strong></div><div class="setting"><span>Days remaining</span><strong>${current.days} days</strong></div><div class="setting"><span>Future effective rate</span><strong>${money(current.rate)}/kWh</strong></div></div>`;
    const comparison=`<div class="comparison-grid"><section class="comparison-card">${previous.continueWithinBudget?pill('Within budget'):pill('Over budget','pill-amber','alert')}<h3>Continue previous plan</h3><strong class="comparison-amount">${money(previous.continueCost)}</strong><p>Projected total cycle cost, including ${money(current.incurred)} already spent.</p><div class="comparison-row"><span>${previous.continueWithinBudget?'Unspent budget':'Projected overshoot'}</span><strong>${money(Math.abs(excess))}</strong></div><div class="comparison-row"><span>Activity fulfillment</span><strong>${percent(previous.oldHafi)}</strong></div><div class="comparison-row"><span>Daily energy</span><strong>${number(previous.oldEnergy,4)} kWh</strong></div></section><section class="comparison-card ${feasible?'recalculated':'unaffordable'}">${feasible?pill('Within budget'):pill('Essential shortfall','pill-amber','alert')}<h3>${feasible?'Recalculated remaining usage':'No affordable essential plan'}</h3><strong class="comparison-amount">${feasible?money(current.cost):shortfallText}</strong><p>${feasible?'Projected total cycle cost with the recalculated allocation.':'Additional budget needed to cover the remaining essential hours.'}</p>${feasible?`<div class="comparison-row"><span>Unspent budget</span><strong>${money(current.budget-current.cost)}</strong></div><div class="comparison-row"><span>Activity fulfillment</span><strong>${percent(current.hafi)}</strong></div><div class="comparison-row"><span>Daily energy</span><strong>${number(current.energy,4)} kWh</strong></div>`:`<div class="comparison-row"><span>Essentials-only cycle cost</span><strong>${money(current.minimumCost)}</strong></div><p class="metric-explanation">The essential-budget check found this gap before GA ran. No below-minimum allocation is presented as a solution.</p>`}</section></div>`;
    const difference=previous.projectedCostDifference;
    const costNote=!feasible?'':Math.abs(difference)<1e-9?'Both plans have the same projected cost.':`The revised plan's projected cost is ${Math.abs(difference)<0.01?'less than ₱0.01':money(Math.abs(difference))} ${difference>0?'lower':'higher'} than continuing the previous plan.`;
    const allocations=feasible?`<section class="panel plan-detail"><div class="panel-heading"><div><h2>How the daily hours change</h2><p class="panel-subtitle">The new allocation preserves every stated minimum</p></div></div><div class="table-wrap"><table class="data-table"><thead><tr><th scope="col">Activity</th><th scope="col" class="number">Minimum</th><th scope="col" class="number">Previous plan</th><th scope="col" class="number">Recalculated</th><th scope="col" class="number">Desired</th></tr></thead><tbody>${p.activities.map((a,i)=>`<tr><td>${esc(a.name)}</td><td class="number">${hours(a.minHours)} h</td><td class="number">${hours(previous.oldAllocationHours[i])} h</td><td class="number">${hours(current.allocationHours[i])} h</td><td class="number">${hours(a.targetHours)} h</td></tr>`).join('')}</tbody></table></div><p class="metric-explanation">${costNote} This is a modeled comparison, not measured savings.</p>${previous.equivalentAllocation?'<p class="metric-explanation">The allocations differ but have the same HAFI and daily energy under this model. They are equivalent in these objective values.</p>':''}${hafiExplanation(p,current)}</section>`:'';
    return `${liveIntro(result)}${settings}${comparison}<p class="metric-explanation">Essentials-only HAFI baseline: ${percent(p.hafiFloor)}. Each displayed HAFI includes this baseline.</p>${allocations}<div class="panel-note">${icon('info')}<p>The ${money(current.incurred)} already spent is identical in both projections. Only the ${current.days} remaining days use the submitted ${money(current.rate)}/kWh rate.</p></div>${auditDetails(result)}`;
  }

  function dateText(value) {
    const date=new Date(value);
    return Number.isNaN(date.getTime())?'Unknown save time':date.toLocaleString('en-PH',{dateStyle:'medium',timeStyle:'short',timeZone:'Asia/Manila'})+' PHT';
  }

  function householdPayload() {
    return JSON.parse(JSON.stringify({...state.draft,householdId:state.draftSourceId||state.profileId,householdName:state.householdName,billingDays:state.draft.days,incurred:0,seed:0}));
  }

  function householdSavePanel() {
    return `<section class="panel household-save-panel"><div><h2>Keep your household settings</h2><p class="panel-subtitle">Save these inputs to reopen them after a refresh. Saving settings does not run GA.</p></div><div class="household-save-row"><label class="field"><span>Household name</span><input type="text" id="household-name" maxlength="80" value="${esc(state.householdName)}" placeholder="For example, Our home"></label><div class="form-actions"><button type="button" class="button button-primary" id="save-household" data-action="save-household">${state.savedHousehold?'Update saved household':'Save household'}</button>${state.savedHousehold?'<button type="button" class="button button-secondary" id="save-household-copy" data-action="save-household-copy">Save as new</button>':''}<a class="button button-secondary" href="#saved">Open saved work</a></div></div><p class="update-hint" id="household-save-status"></p><div id="save-feedback" role="status" aria-live="polite">${errorMarkup('save')}${state.saveMessage?`<p class="save-confirmation">${esc(state.saveMessage)}</p>`:''}</div></section>`;
  }

  async function saveHousehold(asNew=false) {
    if(state.backend!=='online'||!state.persistence||state.saveBusy||state.busy)return;
    const token=saveRequests.begin(),existing=asNew?null:state.savedHousehold;
    const payload={name:state.householdName,configuration:householdPayload()};
    if(existing)payload.expectedVersion=existing.version;
    state.saveBusy=true;state.saveMessage='';state.error=null;updateConnectionUI();
    if($('#save-feedback'))$('#save-feedback').innerHTML='<p class="pending-indicator">Saving the submitted household settings…</p>';
    try{
      const result=existing?await api.updateHousehold(existing.id,payload,{signal:token.signal}):await api.saveHousehold(payload,{signal:token.signal});
      if(!token.isCurrent())return;
      state.savedHousehold=result;state.householdName=result.name;state.householdChanged=false;state.saveBusy=false;state.savedLoaded=false;
      state.saveMessage=`Saved “${result.name}”, version ${result.version}. Previous calculation records are unchanged.`;
      render();announce(state.saveMessage);
    }catch(error){
      if(!token.isCurrent())return;
      state.saveBusy=false;state.error=error;state.errorOrigin='save';render();announce('The household save was not confirmed. Your draft is still here.');
    }
  }

  function installHouseholdDraft(configuration,name,savedHousehold=null) {
    const candidate=data.profiles.find(p=>p.id===configuration.householdId);
    if(candidate)state.profileId=candidate.id;
    resetDraft();
    state.draft={budget:configuration.budget,rate:configuration.rate,days:configuration.billingDays,fixedEnergy:configuration.fixedEnergy,activities:configuration.activities.map(a=>({...a}))};
    state.householdName=name||configuration.householdName;state.draftSourceId=configuration.householdId;
    state.draftOrigin=savedHousehold?'Saved household settings':'Inputs from an earlier calculation';
    state.savedHousehold=savedHousehold;state.householdChanged=!savedHousehold;state.dirty=true;
  }

  function showPage(page) {
    state.page=page;render();
    if(window.location.hash!==`#${page}`)window.location.hash=page;
  }

  async function openHousehold(id) {
    if(state.backend!=='online')return;
    saveRequests.invalidate();state.saveBusy=false;
    const token=requests.begin();state.busy='load';state.savedError=null;render();
    try{
      const result=await api.getHousehold(id,{signal:token.signal});
      if(!token.isCurrent())return;
      installHouseholdDraft(result.configuration,result.name,result);
      showPage('household');announce(`Opened ${result.name}, version ${result.version}. Generate a plan for these settings.`);
    }catch(error){
      if(!token.isCurrent())return;
      state.busy=null;state.savedError=error;render();announce('The saved household could not be opened.');
    }
  }

  async function loadSavedWork(reset=false) {
    if(state.backend!=='online'||!state.persistence){if(state.page==='saved')render();return;}
    if(reset){state.householdOffset=0;state.recordOffset=0;}
    const token=savedLists.begin();state.savedLoading=true;state.savedError=null;
    if(state.page==='saved')render();
    const outcomes=await Promise.allSettled([
      api.listHouseholds({limit:10,offset:state.householdOffset},{signal:token.signal}),
      api.listRecords({limit:10,offset:state.recordOffset,householdId:state.savedFilterId||undefined},{signal:token.signal})
    ]);
    if(!token.isCurrent())return;
    state.savedLoading=false;
    const failures=outcomes.filter(o=>o.status==='rejected');
    if(failures.length)state.savedError=failures[0].reason;
    else{
      const households=outcomes[0].value,records=outcomes[1].value;
      state.households=households.items;state.householdTotal=households.total;
      state.records=records.items;state.recordTotal=records.total;state.savedLoaded=true;
    }
    if(state.page==='saved')render();
  }

  function savedErrorMarkup() {
    return state.savedError?`<div class="validation-result error" role="alert"><h3>Saved work could not be loaded.</h3><p>${esc(state.savedError.message)}</p><button class="button button-secondary" type="button" data-action="refresh-saved">Try again</button></div>`:'';
  }

  function pager(kind,offset,total) {
    if(total<=10&&offset===0)return '';
    return `<div class="saved-pager"><button type="button" class="button button-secondary" data-action="saved-page" data-kind="${kind}" data-offset="${Math.max(0,offset-10)}" ${offset===0||state.savedLoading?'disabled':''}>Previous</button><span>${total?Math.min(offset+1,total):0}–${Math.min(offset+10,total)} of ${total}</span><button type="button" class="button button-secondary" data-action="saved-page" data-kind="${kind}" data-offset="${offset+10}" ${offset+10>=total||state.savedLoading?'disabled':''}>Next</button></div>`;
  }

  function savedWork() {
    if(state.backend!=='online'||!state.persistence)return `<section class="empty-state">${icon('home')}<h2>Connect to your saved work.</h2><p>Run the current Python app and open its local address to load household settings and calculation history.</p><button type="button" class="button button-primary" data-action="retry">Retry connection</button></section>`;
    if(!state.savedLoaded)return `${savedErrorMarkup()}${state.savedLoading?'<p class="pending-indicator" role="status">Loading saved households and calculations…</p>':''}`;
    const households=state.households.map(h=>`<article class="saved-item"><div class="saved-item-heading"><h3>${esc(h.name)}</h3><span class="pill">Version ${h.version}</span></div><p>${h.activityCount} activities · ${money(h.budget)} cycle budget · ${money(h.rate)}/kWh</p><small>Updated ${esc(dateText(h.updatedAt))}</small><div class="form-actions"><button type="button" class="button button-primary" data-action="open-household" data-id="${esc(h.id)}">Open household</button><button type="button" class="button button-secondary" data-action="filter-household" data-id="${esc(h.id)}" data-name="${esc(h.name)}">View calculations</button></div></article>`).join('');
    const records=state.records.map(r=>`<article class="saved-item"><div class="saved-item-heading"><h3>${esc(r.householdName||'Unlinked household')}</h3>${pill(r.status==='FEASIBLE'?'Feasible plan':'Essential shortfall',r.status==='FEASIBLE'?'':'pill-amber',r.status==='FEASIBLE'?'check':'alert')}</div><p>${r.kind==='recalculate'?'Adaptive recalculation':'Household plan'} · ${r.status==='FEASIBLE'?`${money(r.cost)} projected cost · ${percent(r.hafi)} HAFI`:`${money(r.shortfall)} additional budget needed`}</p><small>${esc(dateText(r.createdAt))}${r.householdVersion?` · Associated settings v${r.householdVersion}`:''}</small><div class="form-actions"><button type="button" class="button button-secondary" data-action="open-record" data-id="${esc(r.id)}">Open calculation</button></div></article>`).join('');
    return `${savedErrorMarkup()}<div class="saved-toolbar"><p>${state.savedLoading?'Refreshing saved work…':`${state.householdTotal} saved ${state.householdTotal===1?'household':'households'} · ${state.recordTotal} ${state.savedFilterId?'matching ':''}calculation ${state.recordTotal===1?'record':'records'}`}</p><button type="button" class="button button-secondary" data-action="refresh-saved" ${state.savedLoading?'disabled':''}>Refresh list</button></div><div class="saved-work-grid"><section class="panel"><div class="panel-heading"><div><h2>Your households</h2><p class="panel-subtitle">Reopen the latest saved settings.</p></div><a class="small-link" href="#household">Household setup</a></div>${households||'<p class="metric-explanation">No households saved yet. Name and save one in Household setup.</p>'}${pager('households',state.householdOffset,state.householdTotal)}</section><section class="panel"><div class="panel-heading"><div><h2>Calculation history</h2><p class="panel-subtitle">Original results, including analytical shortfalls. Submitted inputs can differ from the associated saved settings.</p></div></div>${state.savedFilterId?`<div class="saved-filter">${esc(state.savedFilterName)}<button type="button" class="saved-text-button" data-action="clear-filter">Show all calculations</button></div>`:''}${records||'<p class="metric-explanation">No matching calculations yet. Accepted live calculations are saved automatically.</p>'}${pager('records',state.recordOffset,state.recordTotal)}</section></div>${state.busy==='load'?'<p class="pending-indicator" role="status">Opening the saved item…</p>':''}${state.openRecord?storedRecordView():''}`;
  }

  async function openRecord(id) {
    if(state.backend!=='online')return;
    const token=requests.begin();state.busy='load';state.savedError=null;state.openRecord=null;render();
    try{
      const result=await api.getRecord(id,{signal:token.signal});
      if(!token.isCurrent())return;
      state.openRecord=result;state.busy=null;showPage('saved');
      const section=$('#saved-record');if(section){section.focus({preventScroll:true});section.scrollIntoView({block:'start'});}
      announce('The original calculation was opened without rerunning GA.');
    }catch(error){
      if(!token.isCurrent())return;
      state.busy=null;state.savedError=error;render();announce('The calculation record could not be opened.');
    }
  }

  function storedRecordView() {
    const result={...state.openRecord.result,record:state.openRecord.record},input=result.input,record=result.record;
    const reusable=record.kind==='plan'&&result.status==='FEASIBLE'&&input.incurred===0&&input.days===input.billingDays;
    const inputDetails=`<details class="details"><summary>Original submitted household inputs</summary><p>Household: ${esc(input.householdName)}. Budget ${money(input.budget)}; already spent ${money(input.incurred)}; ${input.days} remaining days of ${input.billingDays}; rate ${money(input.rate)}/kWh; fixed energy ${number(input.fixedEnergy,4)} kWh/day.</p><div class="table-wrap"><table class="data-table"><thead><tr><th>Activity</th><th class="number">Watts</th><th class="number">Minimum h</th><th class="number">Desired h</th><th class="number">Available h</th></tr></thead><tbody>${input.activities.map(a=>`<tr><td>${esc(a.name)}</td><td class="number">${number(a.watts,2)}</td><td class="number">${hours(a.minHours)}</td><td class="number">${hours(a.targetHours)}</td><td class="number">${hours(a.maxHours)}</td></tr>`).join('')}</tbody></table></div></details>`;
    return `<section id="saved-record" class="stored-record" tabindex="-1"><div class="section-heading"><div><h2>Original calculation record</h2><p class="panel-subtitle">Reopened without rerunning the algorithm or replacing its inputs.</p></div><button type="button" class="button button-secondary" data-action="close-record">Close record</button></div><div class="form-actions saved-record-actions">${reusable?'<button type="button" class="button button-primary" data-action="resume-plan">Use as starting plan</button>':''}<button type="button" class="button button-secondary" data-action="use-record-inputs">Use inputs for a new cycle</button>${record.previousRecordId?`<button type="button" class="button button-secondary" data-action="open-record" data-id="${esc(record.previousRecordId)}">Open starting record</button>`:''}</div>${inputDetails}${result.comparison?liveRecoveryResult(result):livePlanView(result)}</section>`;
  }

  function useRecordInputs() {
    if(!state.openRecord)return;
    const input=state.openRecord.result.input;
    installHouseholdDraft(input,input.householdName);
    state.saveMessage='These inputs are a new full-cycle draft. The original calculation remains in history.';
    showPage('household');announce('Original household inputs loaded into a new full-cycle draft.');
  }

  function resumePlan() {
    if(!state.openRecord)return;
    const {record,result}=state.openRecord,input=result.input;
    if(record.kind!=='plan'||result.status!=='FEASIBLE'||input.incurred!==0||input.days!==input.billingDays)return;
    installHouseholdDraft(input,input.householdName);
    state.live={...result,record};state.liveRestored=true;state.dirty=false;state.mode='live';
    state.adaptiveDraft={budget:input.budget,incurred:0,days:input.billingDays,rate:input.rate};
    showPage('adaptive');announce('The saved allocation is ready as the starting plan for a new update.');
  }

  async function downloadAudit(button) {
    const result=state.page==='saved'&&state.openRecord?{...state.openRecord.result,record:state.openRecord.record}:state.page==='adaptive'&&state.recovery?state.recovery:state.live;
    if(!result||button.disabled)return;
    const feedback=button.closest('.audit-download')?.querySelector('[data-export-status]');
    button.disabled=true;button.textContent='Preparing download…';
    if(feedback)feedback.textContent='';
    try{
      // Keep server JSON text intact: reserializing in JavaScript would change
      // Python floats such as 12.0 and invalidate the stored snapshot checksum.
      const text=result.record?await api.exportRecord(result.record.id):JSON.stringify(result,null,2)+'\n';
      const blob=new Blob([text],{type:'application/json'});
      const url=URL.createObjectURL(blob),link=document.createElement('a');
      link.href=url;link.download=`kuryentipid-${result.comparison?'recalculation':'plan'}-${result.provenance.requestSha256.slice(0,10)}.json`;
      link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
      if(feedback)feedback.textContent='Audit JSON downloaded.';
    }catch(error){
      if(feedback)feedback.textContent=`Download was not completed. ${error.message}`;
    }finally{
      button.disabled=false;button.textContent='Download audit JSON';
    }
  }

  function renderV3Dashboard() {
    const section = document.createElement('section');
    section.className = 'panel';
    let record;
    const results = window.KuryenTipidV3Results;
    try {
      record = results.readRecords()[0];
    } catch {
      // A browser with storage disabled can still open the V3 planner.
    }
    if (record) {
      section.innerHTML = '<h2>Latest V3 calculation</h2>';
      results.appendPlan(section, record);
    } else {
      section.innerHTML = '<h2>No V3 plan saved yet</h2><p>Calculate a plan in the V3 appliance planner, then return here to see the appliances under each category.</p>';
    }
    container.replaceChildren(section);
  }

  function render() {
    const p = state.page!=='research'&&state.mode==='live'&&state.live ? state.live.profile : profile();
    const info = pages[state.page];
    const v3Dashboard = state.page === 'overview' && new URLSearchParams(window.location.search).get('planner') === 'v3';
    $('#breadcrumb-page').textContent = info[0];
    $('#page-title').textContent = info[1];
    $('#page-description').textContent = state.mode==='live'&&state.page==='adaptive'?'Compare continuing your previous allocation with a new plan for the remaining days.':state.mode==='live'&&['overview','plan'].includes(state.page)?(state.liveRestored?'An original calculation reopened from local history without rerunning GA.':'A new calculation from your submitted inputs using the preserved Python GA.'):info[2];
    $('#page-action').innerHTML = state.page==='overview'?'<a class="button button-primary" href="#plan">'+icon('sliders')+(state.mode==='live'?'View calculated plan':'View saved GA plan')+'</a>':'';
    if (v3Dashboard) {
      $('#page-title').textContent = 'V3 plan overview';
      $('#page-description').textContent = 'Select an activity or Fixed load to see its appliances.';
      $('#page-action').innerHTML = '<a class="button button-primary" href="/v3">Open V3 planner</a> <a class="button button-secondary" href="/#overview">Standard overview</a>';
    } else if (state.page === 'overview' && window.location.protocol !== 'file:') {
      $('#page-action').insertAdjacentHTML('beforeend', ' <a class="button button-secondary" href="/?planner=v3#overview">View V3 dashboard</a>');
    }
    document.title = `${v3Dashboard ? 'V3 plan overview' : info[0]} · KuryenTipid`;
    document.querySelectorAll('.navigation a').forEach(link=>{
      if(link.dataset.page===state.page)link.setAttribute('aria-current','page'); else link.removeAttribute('aria-current');
    });
    $('#profile-options').innerHTML = data.profiles.map(item=>`<button type="button" class="profile-option" data-profile="${item.id}" aria-pressed="${item.id===state.profileId}">${esc(item.name.replace(' household',''))}</button>`).join('');
    $('#sample-id').textContent = `${p.id} · ${state.page==='household'?state.draft.activities.length:p.activities.length} activities`;
    const builders = {overview, household, plan:budgetPlan, adaptive, research, saved:savedWork};
    $('.profile-switcher').hidden = state.page === 'saved' || v3Dashboard;
    if (v3Dashboard) renderV3Dashboard();
    else container.innerHTML = state.dirty&&['overview','plan','adaptive'].includes(state.page)?draftLocked():builders[state.page]();
    updateConnectionUI();
    if(state.page==='saved'&&!state.savedLoaded&&!state.savedLoading&&!state.savedError&&state.backend==='online'&&state.persistence)loadSavedWork();
  }

  document.addEventListener('click', event=>{
    if(event.target.closest('.skip-link')){event.preventDefault();$('#main-content').focus();return;}
    const loadPlan=event.target.closest('[data-load-plan]');
    if(loadPlan){resetDraft(loadPlan.dataset.loadPlan);}
    const sample = event.target.closest('[data-profile]');
    if(sample){state.profileId=sample.dataset.profile;resetDraft();render();$(`[data-profile="${state.profileId}"]`).focus();announce(`${profile().name} sample loaded. Temporary edits reset.`);return;}
    const action = event.target.closest('[data-action]');
    if(!action)return;
    if(action.dataset.action==='generate'){generatePlan();return;}
    if(action.dataset.action==='save-household'){saveHousehold();return;}
    if(action.dataset.action==='save-household-copy'){saveHousehold(true);return;}
    if(action.dataset.action==='refresh-saved'){loadSavedWork(true);return;}
    if(action.dataset.action==='open-household'){openHousehold(action.dataset.id);return;}
    if(action.dataset.action==='open-record'){openRecord(action.dataset.id);return;}
    if(action.dataset.action==='close-record'){if(state.busy==='load'){requests.invalidate();state.busy=null;}state.openRecord=null;render();return;}
    if(action.dataset.action==='use-record-inputs'){useRecordInputs();return;}
    if(action.dataset.action==='resume-plan'){resumePlan();return;}
    if(action.dataset.action==='filter-household'){state.savedFilterId=action.dataset.id;state.savedFilterName=action.dataset.name;state.recordOffset=0;state.savedLoaded=false;loadSavedWork();return;}
    if(action.dataset.action==='clear-filter'){state.savedFilterId='';state.savedFilterName='';state.recordOffset=0;state.savedLoaded=false;loadSavedWork();return;}
    if(action.dataset.action==='saved-page'){state[action.dataset.kind==='households'?'householdOffset':'recordOffset']=Number(action.dataset.offset);state.savedLoaded=false;loadSavedWork();return;}
    if(action.dataset.action==='retry'){connectBackend();return;}
    if(action.dataset.action==='samples'){if(state.dirty)resetDraft();else state.mode='samples';render();return;}
    if(action.dataset.action==='live'){state.mode='live';render();return;}
    if(action.dataset.action==='download'){downloadAudit(action);return;}
    if(action.dataset.action==='reset'){resetDraft();render();announce('Saved sample restored.');return;}
    if(action.dataset.action==='add'){
      state.draft.activities.push({id:`custom_${Date.now()}`,name:'New activity',device:'',watts:50,minHours:0,targetHours:1,maxHours:4});markDirty();render();const fields=document.querySelectorAll('[data-key=name]');fields[fields.length-1].focus();announce('Activity added to the draft.');return;
    }
    if(action.dataset.action==='remove'){state.draft.activities.splice(Number(action.dataset.index),1);markDirty();render();$('[data-action="add"]').focus();announce('Activity removed from the draft.');}
  });
  document.addEventListener('input', event=>{
    const input=event.target;
    if(input.id==='household-name'){state.householdName=input.value;markDirty();return;}
    if(input.matches('[data-adaptive]')){state.adaptiveDraft[input.dataset.adaptive]=readNumber(input.value);markAdaptiveDirty();return;}
    if(input.matches('[data-field]')){state.draft[input.dataset.field]=readNumber(input.value);markDirty();}
    if(input.matches('[data-activity]')){const a=state.draft.activities[Number(input.dataset.activity)];a[input.dataset.key]=input.type==='text'?input.value:readNumber(input.value);markDirty();}
  });
  document.addEventListener('change',event=>{
    const id=event.target.id;
    if(id==='plan-type'){state.planType=event.target.value;render();$('#plan-type').focus();announce(`${planLabels[state.planType]} saved scenario loaded.`);}
    if(id==='overrun'||id==='rate-change'){if(id==='overrun')state.overrun=Number(event.target.value);else state.rateChange=Number(event.target.value);render();$(`#${id}`).focus();announce('Saved adaptive example updated.');}
  });
  document.addEventListener('submit',event=>{if(event.target.id==='household-form'){event.preventDefault();checkDraft();}if(event.target.id==='adaptive-form'){event.preventDefault();recalculatePlan();}});
  $('#about-button').addEventListener('click',()=>$('#about-dialog').showModal());
  $('#close-dialog').addEventListener('click',()=>$('#about-dialog').close());
  $('#dialog-done').addEventListener('click',()=>$('#about-dialog').close());
  function navigate() {const name=window.location.hash.slice(1),next=Object.hasOwn(pages,name)?name:'overview';if(next!==state.page&&state.busy==='load'){requests.invalidate();state.busy=null;}state.page=next;render();if(state.page==='saved'&&!state.savedLoaded&&!state.savedLoading&&!state.savedError)loadSavedWork();}
  window.addEventListener('hashchange',()=>{navigate();$('#main-content').focus({preventScroll:true});window.scrollTo({top:0,behavior:'instant'});});
  resetDraft();navigate();connectBackend();
})();
