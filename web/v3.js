"use strict";

const byId = id => document.getElementById(id);
const form = byId("planner");
const statusLine = byId("status");
const storageKey = "kuryentipid-v3-plans";
let scenario;
let example;
let records = [];
let previous = null;
let busy = false;

const budgetFields = [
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
const exampleNames = {
  fan: "Midea 55 W fan", aircon: "Carrier 465 W window AC", tv: "Samsung LED TV",
  led: "Philips LED bulb", rice_cooker: "Hanabishi rice cooker",
};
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

function field(record, key, label) {
  const wrapper = node("label", null, "field");
  wrapper.append(node("span", label));
  const input = node("input");
  const value = record[key];
  if (typeof value === "boolean") {
    input.type = "checkbox";
    input.checked = value;
  } else {
    input.value = value;
    input.required = true;
    if (key.endsWith("_id")) input.pattern = "[A-Za-z0-9_\\-]{1,64}";
    else {
      input.inputMode = typeof value === "number" ? "numeric" : "decimal";
      input.pattern = typeof value === "number" ? "[0-9]+" : "[0-9]+([.][0-9]+)?";
    }
  }
  input.addEventListener("input", () => {
    record[key] = typeof value === "boolean" ? input.checked :
      typeof value === "number" ? Number(input.value) : input.value;
  });
  wrapper.append(input);
  return wrapper;
}

function renderForm() {
  byId("budget").replaceChildren(...budgetFields.map(([key, label]) => field(scenario, key, label)));
  const panels = sections.map(([key, title, fields, blank]) => {
    const section = node("section", null, "panel mb-20");
    section.append(node("h2", title));
    if (key === "methods") section.append(node("p", "Use the same activity ID on each appliance choice that can serve that activity.", "panel-subtitle"));
    scenario[key].forEach((row, index) => {
      const group = node("fieldset", null, "form-grid mb-20");
      group.append(node("legend", `${title} · ${index + 1}`));
      group.append(...fields.map(([key, label]) => field(row, key, label)));
      group.append(button("Remove", () => {
        scenario[key].splice(index, 1);
        renderForm();
      }));
      section.append(group);
    });
    section.append(button("Add row", () => {
      scenario[key].push(blank());
      renderForm();
      const panels = byId("configuration").children;
      const added = panels[sections.findIndex(([id]) => id === key)].querySelectorAll("fieldset");
      added[added.length - 1].querySelector("input").focus();
    }));
    return section;
  });
  byId("configuration").replaceChildren(...panels);
  byId("shock").hidden = scenario.scenario_id !== example.scenario_id;
  form.hidden = false;
}

function applianceLabel(id, input) {
  return input.scenario_id === example.scenario_id && exampleNames[id] ? exampleNames[id] : name(id);
}

function renderPlan(record) {
  const container = byId("result");
  const {summary} = record.output;
  const section = node("section", null, "panel plan-detail");
  section.append(node("h2", "Plan results"));
  if (record.output.status !== "FEASIBLE") {
    const messages = {
      ESSENTIAL_SHORTFALL: "The remaining budget cannot cover essential activities.",
      BASELINE_ONLY_SHORTFALL: "The remaining budget cannot cover fixed and committed electricity use.",
      AGGREGATE_PHYSICAL_INFEASIBLE: "Available appliance hours cannot cover essential activities.",
      COMPLETED_CYCLE: "This billing cycle is complete.",
      BASELINE_ONLY_FEASIBLE: "Fixed and committed electricity use fits within the budget.",
    };
    section.append(node("p", messages[record.output.status] || name(record.output.status)));
    if (Number(summary.shortfall_php) > 0) section.append(node("strong", `Additional funds needed: ${money(summary.shortfall_php)}`));
    if (summary.completed_cost_php != null) section.append(node("p", `Final cost ${money(summary.completed_cost_php)}`));
  } else {
    section.append(node("p", `${money(summary.projected_cost_php)} projected · ${(100 * summary.hafi).toFixed(2)}% activity fulfillment · ${Number(summary.total_energy_kwh_day)} kWh/day`));
    for (const activity of summary.activity_hours_day) {
      const category = node("details", null, "activity-category");
      const heading = node("summary", null, "v3-activity-heading");
      heading.append(
        node("strong", name(activity.activity_id)),
        node("span", `${Number(activity.hours_day)} h/day`),
        node("span", null, "activity-chevron"),
      );
      heading.lastChild.setAttribute("aria-hidden", "true");
      category.append(heading);
      const appliances = node("div", null, "activity-appliances");
      const hoursByAppliance = new Map();
      for (const method of summary.positive_method_allocations) {
        if (method.activity_id !== activity.activity_id) continue;
        const id = method.appliance_id;
        hoursByAppliance.set(id, (hoursByAppliance.get(id) || 0) + Number(method.hours_day));
      }
      const list = node("ul");
      for (const [id, allocatedHours] of hoursByAppliance) {
        const row = node("li");
        row.append(node("strong", applianceLabel(id, record.input)), node("span", `${allocatedHours} h/day`));
        list.append(row);
      }
      appliances.append(list.childElementCount ? list : node("p", "No appliance hours allocated."));
      category.append(appliances);
      section.append(category);
    }
    section.append(node("p", `Fixed daily consumption: ${record.input.fixed_energy_kwh_day} kWh/day`, "panel-subtitle"));
  }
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
  container.replaceChildren(section);
}

function loadRecord(record) {
  previous = record;
  scenario = structuredClone(record.input);
  renderForm();
  renderPlan(record);
  statusLine.textContent = "Saved plan opened.";
}

function renderHistory() {
  const actions = records.map(record => button(
    `${new Date(record.created).toLocaleString()} · ${record.input.remaining_days} days left`, () => {
      if (!busy) loadRecord(record);
    }));
  byId("history").replaceChildren(...(actions.length ? actions : [node("p", "No saved plans yet.")]));
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (busy) return;
  const input = structuredClone(scenario);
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
    const record = {id: crypto.randomUUID(), created: new Date().toISOString(), input, output, previousId: previous?.id};
    let message = "Plan saved in this browser.";
    try {
      localStorage.setItem(storageKey, JSON.stringify([record, ...records]));
    } catch {
      message = "Plan calculated. Browser storage is unavailable or full.";
    }
    records.unshift(record);
    previous = record;
    renderPlan(record);
    renderHistory();
    statusLine.textContent = message;
  } catch (error) {
    statusLine.textContent = error.message;
  } finally {
    busy = false;
    submit.disabled = false;
  }
});

byId("example").addEventListener("click", () => {
  if (busy) return;
  scenario = structuredClone(example);
  previous = null;
  byId("result").replaceChildren();
  renderForm();
  statusLine.textContent = "Example loaded. The refrigerator is included in fixed daily consumption.";
});
byId("shock").addEventListener("click", () => {
  if (busy) return;
  scenario.incurred_php = "460.40";
  scenario.remaining_days = 10;
  scenario.rate_php_per_kwh = "12";
  renderForm();
  statusLine.textContent = "Example day 20 loaded. Spending includes two ₱32.50 adjustments. Calculate to see the revised plan.";
});

async function initialize() {
  try {
    const response = await fetch("/api/v3/example");
    if (!response.ok) throw new Error("The six-appliance example could not be loaded.");
    example = await response.json();
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) || "[]");
      if (Array.isArray(saved)) records = saved;
    } catch {
      statusLine.textContent = "Saved plans could not be opened.";
    }
    scenario = structuredClone(example);
    byId("example").disabled = false;
    renderForm();
    renderHistory();
  } catch (error) {
    statusLine.textContent = error.message;
  }
}
initialize();
