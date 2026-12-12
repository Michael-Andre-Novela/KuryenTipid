(() => {
  "use strict";

  const storageKey = "kuryentipid-v3-plans";
  const exampleNames = {
    fan: "Midea 55 W fan", aircon: "Carrier 465 W window AC", tv: "Samsung LED TV",
    led: "Philips LED bulb", rice_cooker: "Hanabishi rice cooker",
  };
  const name = key => key.replaceAll("_", " ");
  const money = amount => new Intl.NumberFormat("en-PH", {style: "currency", currency: "PHP"}).format(amount);
  const dailyEnergy = amount => `${Number(amount).toLocaleString("en-PH", {maximumFractionDigits: 6})} kWh/day`;

  function readRecords() {
    const records = JSON.parse(localStorage.getItem(storageKey) || "[]");
    return Array.isArray(records) ? records : [];
  }

  function node(tag, text, className) {
    const element = document.createElement(tag);
    if (text != null) element.textContent = text;
    if (className) element.className = className;
    return element;
  }

  function applianceLabel(id, input) {
    return input.scenario_id === "catalog-v3-alternatives" && Object.hasOwn(exampleNames, id)
      ? exampleNames[id] : name(id);
  }

  function fixedAppliances(record) {
    if (Array.isArray(record.fixedAppliances)) return record.fixedAppliances;
    if (record.input.scenario_id === "catalog-v3-alternatives" && Number(record.input.fixed_energy_kwh_day) === 0.54) {
      return [{name: "Condura refrigerator", energy: "0.54"}];
    }
    return [];
  }

  function category(label, total, entries, emptyMessage) {
    const details = node("details", null, "activity-category");
    const heading = node("summary", null, "v3-activity-heading");
    const chevron = node("span", null, "activity-chevron");
    chevron.setAttribute("aria-hidden", "true");
    heading.append(node("strong", label.charAt(0).toUpperCase() + label.slice(1)), node("span", total), chevron);
    const appliances = node("div", null, "activity-appliances");
    const list = node("ul");
    for (const [label, value] of entries) {
      const row = node("li");
      row.append(node("strong", label), node("span", value));
      list.append(row);
    }
    appliances.append(entries.length ? list : node("p", emptyMessage));
    details.append(heading, appliances);
    return details;
  }

  function fixedCategory(record) {
    const total = Number(record.input.fixed_energy_kwh_day);
    const appliances = fixedAppliances(record);
    const entries = appliances.map(appliance => [appliance.name, dailyEnergy(appliance.energy)]);
    const unlisted = total - appliances.reduce((sum, appliance) => sum + Number(appliance.energy), 0);
    if (unlisted > 1e-9) entries.push(["Unitemized fixed load", dailyEnergy(unlisted)]);
    return category("Fixed load", dailyEnergy(total), entries, "No fixed electricity use entered.");
  }

  function appendPlan(section, record, {compact = false} = {}) {
    const {input, output} = record;
    const {summary} = output;
    if (output.status === "FEASIBLE") {
      const cost = money(summary.projected_cost_php);
      if (compact) {
        section.append(node("strong", cost, "overview-cost"), node("h3", "Daily activities"));
      } else {
        const grid = node("div", null, "stats-grid");
        for (const [label, value] of [
          ["Projected cost", cost],
          ["Activity fulfillment", (100 * summary.hafi).toFixed(2) + "%"],
          ["Daily energy", dailyEnergy(summary.total_energy_kwh_day)],
        ]) {
          const card = node("div", null, "stat-card");
          card.append(node("div", label, "stat-heading"), node("strong", value, "stat-number"));
          grid.append(card);
        }
        section.append(grid);
        section.append(node("p", "Budget " + money(input.budget_php) + " · Spent " + money(input.incurred_php)
          + " · " + input.remaining_days + " days left at " + input.rate_php_per_kwh + " ₱/kWh"));
      }
      for (const activity of summary.activity_hours_day) {
        const allocations = new Map();
        for (const method of summary.positive_method_allocations) {
          if (method.activity_id !== activity.activity_id) continue;
          const id = method.appliance_id;
          allocations.set(id, (allocations.get(id) || 0) + Number(method.hours_day));
        }
        for (const method of input.methods) {
          if (method.approved && method.activity_id === activity.activity_id && !allocations.has(method.appliance_id)) {
            allocations.set(method.appliance_id, 0);
          }
        }
        const entries = Array.from(allocations, ([id, hours]) => [
          applianceLabel(id, input), hours > 0 ? `${hours} h/day` : "No hours allocated",
        ]);
        section.append(category(name(activity.activity_id), `${Number(activity.hours_day)} h/day`, entries, "No approved appliances."));
      }
    } else {
      const messages = {
        ESSENTIAL_SHORTFALL: "The remaining budget cannot cover essential activities.",
        BASELINE_ONLY_SHORTFALL: "The remaining budget cannot cover fixed and committed electricity use.",
        AGGREGATE_PHYSICAL_INFEASIBLE: "Available appliance hours cannot cover essential activities.",
        COMPLETED_CYCLE: "This billing cycle is complete.",
        BASELINE_ONLY_FEASIBLE: "Fixed and committed electricity use fits within the budget.",
      };
      section.append(node("p", messages[output.status] || name(output.status)));
      if (Number(summary.shortfall_php) > 0) section.append(node("strong", `Additional funds needed: ${money(summary.shortfall_php)}`));
      if (summary.completed_cost_php != null) section.append(node("p", `Final cost ${money(summary.completed_cost_php)}`));
    }
    section.append(fixedCategory(record));
  }

  const dashboard = document.getElementById("v3-latest-plan");
  if (dashboard) {
    let record;
    try {
      [record] = readRecords();
    } catch {
      dashboard.replaceChildren(node("h2", "Saved plans are unavailable in this browser."));
    }
    if (record) {
      dashboard.replaceChildren(node("h2", record.output.status === "FEASIBLE" ? "Projected cycle cost" : "Latest plan"));
      appendPlan(dashboard, record, {compact: true});
      const actions = node("div", null, "form-actions");
      const link = node("a", "View budget plan", "text-link");
      link.href = "/v3/plan";
      actions.append(link);
      dashboard.append(actions);
    }
  }

  window.KuryenTipidV3Results = {storageKey, readRecords, applianceLabel, fixedAppliances, appendPlan};
})();
