"use strict";

const byId = id => document.getElementById(id);
const form = byId("planner");
const page = document.body.dataset.page;
const statusLine = byId("status");
const {storageKey, readRecords, applianceLabel, fixedAppliances, appendPlan, icon} = window.KuryenTipidV3Results;
let fixedLoads = [];
let scenario;
let example;
let records = [];
let previous = null;
let busy = false;

let activeStep = 0;
const references = new WeakMap();
const defaultInterval = 30;
const durationFields = new Set(["essential_hours", "desired_hours", "available_hours_per_unit",
  "reserved_device_hours", "max_hours_day"]);
const budgetFields = [
  ["interval_minutes", "Planning interval"],
  ["budget_php", "Cycle budget (₱)"],
  ["incurred_php", "Spent so far (₱, including adjustments)"],
  ["remaining_days", "Days remaining"],
  ["rate_php_per_kwh", "Rate for remaining days (₱/kWh)"],
  ["fixed_energy_kwh_day", "Fixed consumption (kWh/day)"],
  ["committed_energy_kwh_day", "Other committed consumption (kWh/day)"],
];
const sections = [
  ["activities", "Household activities", [
    ["activity_id", "Activity ID"], ["essential_hours", "Essential hours/day"], ["desired_hours", "Desired hours/day"],
  ], () => ({activity_id: "", essential_hours: "0", desired_hours: "1"})],
  ["appliances", "Appliance inventory", [
    ["appliance_id", "Appliance ID"], ["quantity", "Quantity"], ["available_hours_per_unit", "Available hours/day per unit"],
    ["reserved_device_hours", "Already reserved hours/day"],
  ], () => ({appliance_id: "", quantity: 1, available_hours_per_unit: "4", reserved_device_hours: "0"})],
  ["methods", "Approved appliance choices", [
    ["method_id", "Choice ID"], ["activity_id", "Activity"], ["appliance_id", "Appliance"],
    ["average_watts", "Average input watts"], ["max_hours_day", "Maximum hours/day"], ["approved", "Approved"],
  ], () => ({method_id: "", activity_id: "", appliance_id: "", average_watts: "0", max_hours_day: "4", approved: true})],
];
const name = key => key.replaceAll("_", " ");
const money = amount => new Intl.NumberFormat("en-PH", {style: "currency", currency: "PHP"}).format(amount);
function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function button(text, action) {
  const element = node("button", text, "button button-secondary");
  element.type = "button";
  element.addEventListener("click", action);
  return element;
}

function populateChoices(select, value) {
  const key = select.dataset.reference;
  const rows = key === "activity_id" ? scenario.activities : scenario.appliances;
  select.replaceChildren(new Option("Select…", ""));
  for (const row of rows) {
    if (row[key]) select.add(new Option(name(row[key]), row[key]));
  }
  select.value = value;
}

function field(record, key, label) {
  const wrapper = node("label", null, "field");
  wrapper.append(node("span", label));
  if (key === "interval_minutes") {
    const select = node("select");
    for (const minutes of [30, 15]) {
      const option = node("option", `${minutes} minutes`);
      option.value = minutes;
      select.append(option);
    }
    select.value = scenario.interval_minutes ?? defaultInterval;
    select.addEventListener("change", () => {
      scenario.interval_minutes = Number(select.value);
      form.querySelectorAll("[data-duration]").forEach(input => {
        input.step = scenario.interval_minutes / 60;
      });
    });
    wrapper.append(select);
    return wrapper;
  }
  if (record.method_id !== undefined && ["activity_id", "appliance_id"].includes(key)) {
    const select = node("select");
    select.required = true;
    select.dataset.reference = key;
    references.set(select, record);
    populateChoices(select, record[key]);
    select.onchange = () => { record[key] = select.value; };
    wrapper.append(select);
    return wrapper;
  }
  const input = node("input");
  input.dataset.key = key;
  const value = record[key];
  if (typeof value === "boolean") {
    input.type = "checkbox";
    input.checked = value;
  } else {
    input.value = value;
    input.required = true;
    if (durationFields.has(key)) {
      input.type = "number";
      input.dataset.duration = "";
      input.min = "0";
      input.step = (scenario.interval_minutes ?? defaultInterval) / 60;
    } else if (key.endsWith("_id")) input.pattern = "[A-Za-z0-9_\\-]{1,64}";
    else {
      input.inputMode = typeof value === "number" ? "numeric" : "decimal";
      input.pattern = typeof value === "number" ? "[0-9]+" : "[0-9]+([.][0-9]+)?";
    }
  }
  input.addEventListener("input", () => {
    if (record.method_id === undefined && key.endsWith("_id")) {
      const linked = scenario.methods.filter(method => record[key] && method[key] === record[key]);
      for (const method of linked) method[key] = input.value;
      record[key] = input.value;
      document.querySelectorAll("select[data-reference=" + key + "]").forEach(select => {
        populateChoices(select, references.get(select)[key]);
      });
      return;
    }
    record[key] = typeof value === "boolean" ? input.checked :
      typeof value === "number" ? Number(input.value) : input.value;
  });
  wrapper.append(input);
  return wrapper;
}

function renderFixedLoads() {
  const section = node("section", null, "panel mb-20");
  section.id = "fixed-appliances";
  section.append(
    node("h2", "Fixed appliances"),
    node("p", "Optionally list the appliances included in your fixed consumption total.", "panel-subtitle"),
  );
  fixedLoads.forEach((load, index) => {
    const group = node("fieldset", null, "form-grid mb-20");
    group.append(node("legend", "Fixed appliance"));
    const appliance = node("label", null, "field");
    const input = node("input");
    input.type = "text";
    input.required = true;
    input.maxLength = 60;
    input.value = load.name;
    input.addEventListener("input", () => { load.name = input.value; });
    appliance.append(node("span", "Appliance name"), input);
    group.append(appliance, field(load, "energy", "Consumption (kWh/day)"), button("Remove", () => {
      fixedLoads.splice(index, 1);
      renderForm();
      byId("add-fixed-appliance").focus();
    }));
    section.append(group);
  });
  const add = button("Add fixed appliance", () => {
    fixedLoads.push({name: "", energy: "0"});
    renderForm();
    byId("fixed-appliances").querySelectorAll('input[type="text"]')[fixedLoads.length - 1].focus();
  });
  add.id = "add-fixed-appliance";
  section.append(add);
  return section;
}

function summarize() {
  if (!form || !scenario) return;
  const listed = fixedLoads.reduce((sum, item) => sum + Number(item.energy), 0);
  const summary = node("dl", null, "submit-summary");
  for (const [label, value] of [
    ["Cycle budget", money(scenario.budget_php)],
    ["Remaining days", scenario.remaining_days],
    ["Activities", scenario.activities.length],
  ]) {
    const item = node("div");
    item.append(node("dt", label), node("dd", value));
    summary.append(item);
  }
  byId("summary").replaceChildren(summary);
  if (page !== "setup") return;
  byId("listed").textContent = Number(listed.toFixed(6)) + " of " +
    scenario.fixed_energy_kwh_day + " kWh/day itemized. Listed appliances are included in the fixed total.";
  for (const group of form.querySelectorAll("#configuration-activities fieldset")) {
    const minimum = group.querySelector('[data-key="essential_hours"]');
    const target = group.querySelector('[data-key="desired_hours"]');
    const error = minimum.valueAsNumber > target.valueAsNumber ? "Desired hours must cover essential hours." : "";
    target.setCustomValidity(error);
    group.querySelector("small").textContent = error;
  }
}

function showStep(index) {
  activeStep = index;
  form.querySelectorAll(".step").forEach((step, i) => { step.hidden = i !== index; });
  form.querySelectorAll(".steps button").forEach((item, i) => {
    if (i === index) item.setAttribute("aria-current", "step");
    else item.removeAttribute("aria-current");
  });
}

function configureSteps() {
  const panels = [form.querySelector("section"), ...byId("configuration").children];
  const nav = node("nav", null, "steps");
  nav.setAttribute("aria-label", "Setup sections");
  ["Budget", "Fixed use", "Activities", "Inventory", "Choices"].forEach((label, i) => {
    panels[i].classList.add("step");
    nav.append(button((i + 1) + "  " + label, () => {
      // Refresh group headings after edits without changing the submitted method order.
      activeStep = i;
      renderForm();
      form.querySelectorAll(".steps button")[i].focus();
    }));
  });
  form.querySelector(".steps")?.remove();
  form.prepend(nav);
  showStep(activeStep);
}

form?.addEventListener("input", summarize);
form?.addEventListener("invalid", event => {
  const step = event.target.closest(".step");
  if (!step || form.querySelector(":invalid") !== event.target) return;
  showStep([...form.querySelectorAll(".step")].indexOf(step));
}, true);

function renderForm() {
  const fields = page === "recovery" ? budgetFields.slice(2, 5) : budgetFields;
  byId("budget").replaceChildren(...fields.map(([key, label]) => field(scenario, key, label)));
  form.hidden = false;
  byId("budget").append(node("p", page === "setup" ?
    "Use the full cycle budget. Include earlier charges in spent so far. Enter fixed use only once." :
    "Include any new charges in spending so far. The new rate applies to the remaining days.", "hint"));
  if (page === "recovery") {
    summarize();
    byId("shock").hidden = scenario.scenario_id !== "catalog-v3-alternatives";
    return;
  }
  const panels = sections.map(([key, title, fields, blank]) => {
    const section = node("section", null, "panel mb-20");
    section.id = `configuration-${key}`;
    section.append(node("h2", title));
    if (key === "methods") section.append(node("p", "Choose one activity and appliance per row. Removing either also removes its linked choices.", "panel-subtitle"));
    const groups = new Map();
    scenario[key].forEach((row, index) => {
      const group = node("fieldset", null, "form-grid mb-20");
      group.append(node("legend", `${title} · ${index + 1}`));
      group.append(...fields.map(([key, label]) => field(row, key, label)));
      group.append(button("Remove", () => {
        if (key !== "methods") {
          const id = fields[0][0];
          if (row[id]) scenario.methods = scenario.methods.filter(method => method[id] !== row[id]);
        }
        scenario[key].splice(index, 1);
        renderForm();
      }));
      if (key === "activities") group.append(node("small"));
      if (key === "methods") {
        if (!groups.has(row.activity_id)) {
          const block = node("div", null, "choices");
          block.append(node("h3", name(row.activity_id) || "Choose an activity"));
          groups.set(row.activity_id, block);
          section.append(block);
        }
        groups.get(row.activity_id).append(group);
        group.dataset.index = index;
        group.querySelector("select").addEventListener("change", () => {
          renderForm();
          byId("configuration-methods").querySelector('[data-index="' + index + '"] select').focus();
        });
      } else section.append(group);
    });
    section.append(button({activities:"Add activity", appliances:"Add appliance", methods:"Add choice"}[key], () => {
      scenario[key].push(blank());
      renderForm();
      const added = byId(`configuration-${key}`).querySelectorAll("fieldset");
      const last = key === "methods" ? byId("configuration-methods").querySelector('[data-index="' +
        (added.length - 1) + '"]') : added[added.length - 1];
      last.querySelector("input").focus();
    }));
    return section;
  });
  const fixed = renderFixedLoads();
  const listed = node("p", null, "hint");
  listed.id = "listed";
  fixed.append(listed);
  byId("configuration").replaceChildren(fixed, ...panels);
  configureSteps();
  summarize();
}

function comparisonRow(label, starting, revised, format, options) {
  const difference = Math.round((revised - starting) * 10 ** options.places) / 10 ** options.places;
  const direction = difference > 0 ? "+" : difference < 0 ? "−" : "";
  const change = format(Math.abs(difference), true);
  const tone = !difference ? "neutral" : options.better * difference > 0 ? "positive" : "negative";
  return {label, starting: format(starting), revised: format(revised), change: direction + change, tone};
}

function comparisonTable(rows, firstColumn = "Measure") {
  const table = node("table", null, "comparison-table");
  const heading = table.createTHead().insertRow();
  for (const label of [firstColumn, "Starting plan", "Revised plan", "Change"]) {
    const cell = node("th", label);
    cell.scope = "col";
    heading.append(cell);
  }
  const body = table.createTBody();
  for (const {label, starting, revised, change, tone} of rows) {
    const row = body.insertRow();
    const measure = node("th", label);
    measure.scope = "row";
    row.append(measure, node("td", starting, "comparison-start"), node("td", revised),
      node("td", change, "comparison-change tone-" + tone));
  }
  return table;
}

function appendComparison(section, original, record) {
  const before = original.output.summary;
  const after = record.output.summary;
  const spare = (plan, summary) => plan.input.budget_php - summary.projected_cost_php;
  const decimal = (value, min, max) => Number(value).toLocaleString("en-PH", {
    minimumFractionDigits: min, maximumFractionDigits: max,
  });
  const hours = value => decimal(value, 0, 2);
  const metrics = [
    comparisonRow("Projected cost", before.projected_cost_php, after.projected_cost_php, money, {places: 2, better: -1}),
    comparisonRow("HAFI", 100 * before.hafi, 100 * after.hafi,
      (value, delta) => decimal(value, 2, 2) + (delta ? " pp" : "%"), {places: 2, better: 1}),
    comparisonRow("Energy", before.total_energy_kwh_day, after.total_energy_kwh_day,
      (value, delta) => decimal(value, 3, 6) + (delta ? "" : " kWh/day"), {places: 6, better: -1}),
    comparisonRow("Budget left", spare(original, before), spare(record, after), money, {places: 2, better: 1}),
    {label: "Essentials", starting: "Met", revised: "Met", change: "Unchanged", tone: "neutral"},
  ];
  const startingHours = new Map(before.activity_hours_day.map(item => [item.activity_id, item.hours_day]));
  const activities = after.activity_hours_day.filter(item => startingHours.has(item.activity_id)).map(item =>
    comparisonRow(name(item.activity_id), startingHours.get(item.activity_id), item.hours_day,
      hours, {places: 2, better: 1}));

  // Several approved methods can use the same appliance for one activity.
  const applianceHours = summary => {
    const totals = new Map();
    for (const method of summary.positive_method_allocations) {
      const key = JSON.stringify([method.activity_id, method.appliance_id]);
      totals.set(key, (totals.get(key) || 0) + Number(method.hours_day));
    }
    return totals;
  };
  const startingAppliances = applianceHours(before);
  const revisedAppliances = applianceHours(after);
  const appliances = [];
  for (const key of new Set([...startingAppliances.keys(), ...revisedAppliances.keys()])) {
    const starting = startingAppliances.get(key) || 0;
    const revised = revisedAppliances.get(key) || 0;
    if (starting === revised) continue;
    const [activity, appliance] = JSON.parse(key);
    const label = name(activity) + " · " + applianceLabel(appliance, record.input);
    const change = (revised > starting ? "+" : "−") + hours(Math.abs(revised - starting));
    appliances.push({label, starting: hours(starting), revised: hours(revised), change, tone: "neutral"});
  }

  const compare = node("section", null, "panel comparison");
  compare.id = "comparison";
  compare.append(node("h3", "Changes from the previous plan"), comparisonTable(metrics));
  if ([...metrics, ...activities].every(row => row.tone === "neutral") && !appliances.length) {
    compare.append(node("p", "No changes from the starting plan.", "comparison-note"));
  }
  const continued = Number(record.input.incurred_php) + record.input.remaining_days *
    record.input.rate_php_per_kwh * before.total_energy_kwh_day;
  const excess = continued - record.input.budget_php;
  compare.append(node("p", "Estimated cost at the new rate and spending with unchanged use: " +
    money(continued) + (excess > 0 ? " · " + money(excess) + " over budget" : " · within budget"), "comparison-note"));
  if (activities.length) {
    compare.append(node("h4", "Activity durations (hours/day)"), comparisonTable(activities, "Activity"));
  }
  compare.append(node("h4", "Appliance changes (hours/day)"), appliances.length ?
    comparisonTable(appliances, "Activity and appliance") : node("p", "Daily appliance allocations stayed the same."));
  section.append(compare);
}

function renderPlan(record) {
  const container = byId("result");
  const section = node("section", null, "panel plan-detail");
  section.append(node("h2", page === "recovery" ? "Starting plan" :
    record.previousId ? "Revised plan" : "Plan results"));
  appendPlan(section, record);
  const original = records.find(item => item.id === record.previousId);
  if (original?.output.status === "FEASIBLE" && record.output.status === "FEASIBLE") {
    appendComparison(section, original, record);
  }
  if (page !== "recovery" && record.input.remaining_days > 0) {
    const actions = node("div", null, "form-actions");
    const recovery = node("a", "Update this plan", "button button-secondary");
    recovery.href = `/v3/recovery?plan=${encodeURIComponent(record.id)}`;
    actions.append(recovery);
    section.append(actions);
  }
  container.replaceChildren(section);
  if (location.hash === "#comparison") byId("comparison")?.scrollIntoView();
}

function loadRecord(record) {
  previous = record;
  scenario = structuredClone(record.input);
  fixedLoads = structuredClone(fixedAppliances(record));
  if (page === "recovery") renderForm();
  renderPlan(record);
  if (page === "saved") statusLine.textContent = "Saved plan opened.";
}

function renderHistory() {
  const badges = {
    FEASIBLE: "Feasible",
    ESSENTIAL_SHORTFALL: "Essential shortfall",
    BASELINE_ONLY_SHORTFALL: "Baseline shortfall",
    AGGREGATE_PHYSICAL_INFEASIBLE: "Infeasible",
    COMPLETED_CYCLE: "Cycle complete",
    BASELINE_ONLY_FEASIBLE: "Baseline feasible",
  };
  const rows = records.map(record => {
    const {input, output: {summary, status}} = record;
    const date = new Date(record.created);
    const dateLabel = date.toLocaleDateString(undefined, {month: "short", day: "numeric", year: "numeric"});
    const timeLabel = date.toLocaleTimeString(undefined, {hour: "numeric", minute: "2-digit", second: "2-digit"});
    const row = node("tr");
    const time = node("time");
    time.dateTime = record.created;
    time.append(node("span", dateLabel), node("span", timeLabel));
    const saved = node("th");
    saved.scope = "row";
    saved.append(time);
    const feasible = status === "FEASIBLE" || status === "BASELINE_ONLY_FEASIBLE";
    const tone = feasible ? "positive" : status === "COMPLETED_CYCLE" ? "neutral" : "negative";
    const badge = node("td");
    badge.append(node("span", badges[status] ?? name(status).toLowerCase(), "saved-badge tone-" + tone));
    row.append(saved, badge);
    for (const value of [
      summary.projected_cost_php == null ? "—" : money(summary.projected_cost_php),
      money(input.budget_php),
      summary.hafi == null ? "—" : (100 * summary.hafi).toFixed(2) + "%",
      String(input.remaining_days),
      (input.interval_minutes ?? defaultInterval) + " min",
    ]) {
      row.append(node("td", value, "saved-number"));
    }
    const action = button("View plan", () => {
      if (!busy) {
        loadRecord(record);
        byId("result").scrollIntoView({block: "start"});
      }
    });
    action.setAttribute("aria-label", "View plan saved " + dateLabel + " at " + timeLabel);
    action.append(icon("arrow"));
    const actions = node("td");
    actions.append(action);
    row.append(actions);
    return row;
  });
  const history = byId("history");
  if (!rows.length) {
    history.replaceChildren(node("p", "No saved plans yet."));
    return;
  }
  const table = node("table", null, "saved-table");
  table.setAttribute("aria-label", "Saved plans");
  const heading = table.createTHead().insertRow();
  for (const label of ["Saved", "Status", "Projected cost", "Budget", "HAFI", "Days left", "Interval", "Open"]) {
    const cell = node("th", label);
    cell.scope = "col";
    heading.append(cell);
  }
  table.createTBody().append(...rows);
  const scroll = node("div", null, "saved-table-scroll");
  scroll.tabIndex = 0;
  scroll.setAttribute("role", "region");
  scroll.setAttribute("aria-labelledby", "history-title");
  scroll.append(table);
  history.replaceChildren(scroll);
}

form?.addEventListener("submit", async event => {
  event.preventDefault();
  if (busy) return;
  const input = structuredClone(scenario);
  input.interval_minutes ??= defaultInterval;
  const fixedApplianceSnapshot = fixedLoads.map(load => ({name: load.name.trim(), energy: load.energy}));
  const fixedTotal = fixedApplianceSnapshot.reduce((sum, load) => sum + Number(load.energy), 0);
  if (fixedApplianceSnapshot.some(load => !load.name) || fixedTotal > Number(input.fixed_energy_kwh_day) + 1e-9) {
    if (page === "setup") showStep(1);
    statusLine.textContent = "Name each fixed appliance and keep the listed consumption within your fixed total.";
    return;
  }
  const unitCount = input.appliances.reduce((count, appliance) => count + appliance.quantity, 0);
  // Even the shortest generated unit ID takes at least 13 bytes in JSON.
  if (!Number.isSafeInteger(unitCount) || unitCount * 13 > 65536) {
    statusLine.textContent = "The appliance quantities exceed the size supported by one planning request.";
    return;
  }
  input.appliances.forEach((appliance, applianceIndex) => {
    appliance.physical_unit_ids = Array.from({length: appliance.quantity}, (_, index) =>
      `device-${applianceIndex+1}-${index+1}`);
  });
  busy = true;
  const submit = form.querySelector("[type=submit]");
  submit.disabled = true;
  statusLine.textContent = "Calculating the plan…";
  try {
    const response = await fetch("/api/v3/plan", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(input),
    });
    const output = await response.json();
    if (!response.ok) throw new Error(output.error?.message || "Calculation failed.");
    const record = {id: crypto.randomUUID(), created: new Date().toISOString(), input, output, fixedAppliances: fixedApplianceSnapshot, previousId: previous?.id};
    let persisted = false;
    try {
      localStorage.setItem(storageKey, JSON.stringify([record, ...readRecords()]));
      persisted = true;
    } catch {
      statusLine.textContent = "Plan calculated. Browser storage is unavailable or full.";
    }
    records.unshift(record);
    previous = record;

    if (persisted) {
      const anchor = page === "recovery" && output.status === "FEASIBLE" ? "#comparison" : "";
      window.location.assign(`/v3/plan?plan=${encodeURIComponent(record.id)}${anchor}`);
      return;
    }
    renderPlan(record);

  } catch (error) {
    statusLine.textContent = error.message;
  } finally {
    busy = false;
    submit.disabled = false;
  }
});

byId("example")?.addEventListener("click", () => {
  if (busy) return;
  activeStep = 0;
  scenario = structuredClone(example);
  fixedLoads = fixedAppliances({input: example});
  previous = null;
  byId("result").replaceChildren();
  renderForm();
  statusLine.textContent = "Example loaded. The refrigerator is included in fixed daily consumption.";
});
byId("shock")?.addEventListener("click", () => {
  if (busy) return;
  scenario.incurred_php = "460.40";
  scenario.remaining_days = 10;
  scenario.rate_php_per_kwh = "12";
  renderForm();
  statusLine.textContent = "Example day 20 loaded. Spending includes two ₱32.50 adjustments. Calculate to see the revised plan.";
});

async function initialize() {
  try {
    records = readRecords();
  } catch {
    statusLine.textContent = "Saved plans could not be opened.";
  }

  if (page === "saved") {
    renderHistory();
    return;
  }
  if (page === "plan" || page === "recovery") {
    const planId = new URLSearchParams(window.location.search).get("plan");
    if (page === "recovery" && records.length) {
      const label = node("label", null, "field mb-20");
      const select = node("select");
      for (const item of records) {
        select.add(new Option(new Date(item.created).toLocaleString() + " · " + item.input.remaining_days + " days left", item.id));
      }
      select.value = planId || records[0].id;
      select.onchange = () => location.assign("/v3/recovery?plan=" + encodeURIComponent(select.value));
      label.append(node("span", "Starting plan"), select);
      form.before(label);
    }
    const record = planId ? records.find(item => item.id === planId) : records[0];
    if (record && (page === "plan" || record.input.remaining_days > 0)) {
      loadRecord(record);
    } else {
      const section = node("section", null, "panel");
      const message = record ? "This billing cycle is complete." : "There is no saved plan to open.";
      section.append(node("h2", message));
      const action = node("a", "Set up a new plan", "button button-primary");
      action.href = "/v3";
      section.append(action);
      byId("result").replaceChildren(section);
    }
    return;
  }

  try {
    const response = await fetch("/api/v3/example");
    if (!response.ok) throw new Error("The six-appliance example could not be loaded.");
    example = await response.json();
    scenario = structuredClone(example);
    fixedLoads = fixedAppliances({input: example});
    byId("example").disabled = false;
    renderForm();
  } catch (error) {
    statusLine.textContent = error.message;
  }
}
statusLine && new MutationObserver(() => {
  if (statusLine.textContent && form && !form.hidden) statusLine.scrollIntoView({block:"nearest"});
}).observe(statusLine, {childList: true});
initialize();
