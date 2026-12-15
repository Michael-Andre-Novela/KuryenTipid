"use strict";

const byId = id => document.getElementById(id);
const form = byId("planner");
const page = document.body.dataset.page;
const statusLine = byId("status");
const {storageKey, readRecords, applianceLabel, fixedAppliances, appendPlan} = window.KuryenTipidV3Results;
let fixedLoads = [];
let scenario;
let example;
let records = [];
let previous = null;
let busy = false;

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
  ["activities", "Activities", [
    ["activity_id", "Activity ID"], ["essential_hours", "Essential hours/day"], ["desired_hours", "Desired hours/day"],
  ], () => ({activity_id: "", essential_hours: "0", desired_hours: "1"})],
  ["appliances", "Appliances", [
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
    populateChoices(select, record[key]);
    select.onchange = () => { record[key] = select.value; };
    wrapper.append(select);
    return wrapper;
  }
  const input = node("input");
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
      document.querySelectorAll("select[data-reference=" + key + "]").forEach((select, index) => {
        populateChoices(select, scenario.methods[index][key]);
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

function renderForm() {
  const fields = page === "recovery" ? budgetFields.slice(2, 5) : budgetFields;
  byId("budget").replaceChildren(...fields.map(([key, label]) => field(scenario, key, label)));
  form.hidden = false;
  if (page === "recovery") {
    byId("shock").hidden = scenario.scenario_id !== "catalog-v3-alternatives";
    return;
  }
  const panels = sections.map(([key, title, fields, blank]) => {
    const section = node("section", null, "panel mb-20");
    section.id = `configuration-${key}`;
    section.append(node("h2", title));
    if (key === "methods") section.append(node("p", "Choose one activity and appliance per row. Removing either also removes its linked choices.", "panel-subtitle"));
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
      section.append(group);
    });
    section.append(button({activities:"Add activity", appliances:"Add appliance", methods:"Add choice"}[key], () => {
      scenario[key].push(blank());
      renderForm();
      const added = byId(`configuration-${key}`).querySelectorAll("fieldset");
      added[added.length - 1].querySelector("input").focus();
    }));
    return section;
  });
  byId("configuration").replaceChildren(renderFixedLoads(), ...panels);
}

function renderPlan(record) {
  const container = byId("result");
  const {summary} = record.output;
  const section = node("section", null, "panel plan-detail");
  section.append(node("h2", "Plan results"));
  appendPlan(section, record);
  const original = records.find(item => item.id === record.previousId);
  if (original?.output.status === "FEASIBLE" && record.output.status === "FEASIBLE") {
    section.append(node("h3", "Changes from the previous plan"));
    section.append(node("p", `Projected cycle cost · ${money(original.output.summary.projected_cost_php)} → ${money(summary.projected_cost_php)}`));
    // An activity can have multiple methods on one appliance.
    const totals = item => {
      const values = new Map();
      for (const m of item.output.summary.positive_method_allocations) {
        const key = JSON.stringify([m.activity_id, m.appliance_id]);
        values.set(key, (values.get(key) || 0) + Number(m.hours_day));
      }
      return values;
    };
    const before = totals(original), after = totals(record);
    const list = node("ul");
    for (const key of new Set([...before.keys(), ...after.keys()])) {
      const oldHours = before.get(key) || 0, newHours = after.get(key) || 0;
      if (oldHours === newHours) continue;
      const [activity, appliance] = JSON.parse(key);
      list.append(node("li", `${name(activity)} on ${applianceLabel(appliance, record.input)} · ${oldHours} → ${newHours} h/day`));
    }
    section.append(list.childElementCount ? list : node("p", "Daily appliance allocations stayed the same."));
  }
  if (page !== "recovery" && record.input.remaining_days > 0) {
    const actions = node("div", null, "form-actions");
    const recovery = node("a", "Update this plan", "button button-secondary");
    recovery.href = `/v3/recovery?plan=${encodeURIComponent(record.id)}`;
    actions.append(recovery);
    section.append(actions);
  }
  container.replaceChildren(section);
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
  const actions = records.map(record => button(
    `${new Date(record.created).toLocaleString()} · ${record.input.remaining_days} days left`, () => {
      if (!busy) loadRecord(record);
    }));
  byId("history").replaceChildren(...(actions.length ? actions : [node("p", "No saved plans yet.")]));
}

form?.addEventListener("submit", async event => {
  event.preventDefault();
  if (busy) return;
  const input = structuredClone(scenario);
  input.interval_minutes ??= defaultInterval;
  const fixedApplianceSnapshot = fixedLoads.map(load => ({name: load.name.trim(), energy: load.energy}));
  const fixedTotal = fixedApplianceSnapshot.reduce((sum, load) => sum + Number(load.energy), 0);
  if (fixedApplianceSnapshot.some(load => !load.name) || fixedTotal > Number(input.fixed_energy_kwh_day) + 1e-9) {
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
      window.location.assign(`/v3/plan?plan=${encodeURIComponent(record.id)}`);
      return;
    }
    renderPlan(record);
    if (persisted) statusLine.textContent = "Updated plan saved in this browser.";
  } catch (error) {
    statusLine.textContent = error.message;
  } finally {
    busy = false;
    submit.disabled = false;
  }
});

byId("example")?.addEventListener("click", () => {
  if (busy) return;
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
initialize();
