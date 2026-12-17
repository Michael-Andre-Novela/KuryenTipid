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

  function fixedCategory(record, includeCommitted = false) {
    const total = Number(record.input.fixed_energy_kwh_day);
    const appliances = fixedAppliances(record);
    const entries = appliances.map(appliance => [appliance.name, dailyEnergy(appliance.energy)]);
    const unlisted = total - appliances.reduce((sum, appliance) => sum + Number(appliance.energy), 0);
    if (unlisted > 1e-9) entries.push(["Unitemized fixed load", dailyEnergy(unlisted)]);
    const committed = includeCommitted ? Number(record.input.committed_energy_kwh_day ?? 0) : 0;
    if (committed > 0) entries.push(["Other committed use", dailyEnergy(committed)]);
    return category("Fixed load", dailyEnergy(total + committed), entries, "No fixed electricity use entered.");
  }

  function icon(id) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "icon");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(svg.namespaceURI, "use");
    use.setAttribute("href", "#i-" + id);
    svg.append(use);
    return svg;
  }

  function addProgress(heading, activity, goal) {
    const hours = Number(activity.hours_day);
    const desired = Number(goal.desired_hours);
    const minimum = Number(goal.essential_hours);
    const allocatedPercent = desired > 0 ? Math.min(100, hours / desired * 100) : 0;
    const [label, allocated, chevron] = heading.children;
    allocated.textContent = hours + " h / " + desired + " h desired";
    const symbol = node("span", null, "activity-symbol");
    const icons = {cooling: "fan", lighting: "light", entertainment: "tv", rice_cooking: "bolt"};
    symbol.append(icon(Object.hasOwn(icons, activity.activity_id) ? icons[activity.activity_id] : "bolt"));
    const info = node("span", null, "activity-info");
    info.append(label, allocated);
    const progress = node("span", null, "activity-progress");
    const track = node("span", null, "activity-track");
    track.setAttribute("aria-hidden", "true");
    const fill = node("span", null, "activity-fill");
    fill.style.width = allocatedPercent + "%";
    track.append(fill);
    if (minimum > 0 && desired > 0) {
      const marker = node("span", null, "minimum-marker");
      marker.style.left = Math.min(100, minimum / desired * 100) + "%";
      track.append(marker);
    }
    const meta = node("span", null, "activity-meta");
    meta.append(node("span", minimum > 0 ? minimum + " h required" : "No required minimum"),
      node("span", desired > 0 ? Math.round(allocatedPercent) + "% of target" : ""));
    progress.append(track, meta);
    heading.className = "activity-row";
    heading.replaceChildren(symbol, info, chevron, progress);
  }

  function appendActivities(section, {input, output: {summary}}, showProgress = false) {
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
      const entries = Array.from(allocations, ([id, hours]) => {
        const label = applianceLabel(id, input);
        if (!hours) return [label, "No hours allocated"];
        const used = summary.positive_method_allocations.filter(m =>
          m.activity_id === activity.activity_id && m.appliance_id === id);
        const powers = used.map(m => input.methods.find(x => x.method_id === m.method_id)?.average_watts);
        if (powers.some(w => w == null)) return [label, hours + " h/day"];
        const energy = used.reduce((sum, m, i) => sum + m.hours_day * powers[i] / 1000, 0);
        return [label, hours + " h/day · " + [...new Set(powers)].join(" / ") + " W · " +
          dailyEnergy(energy) + " · " + money(energy * input.rate_php_per_kwh) + "/day"];
      });
      const details = category(name(activity.activity_id), `${Number(activity.hours_day)} h/day`, entries, "No approved appliances.");
      if (showProgress) {
        const goal = input.activities.find(item => item.activity_id === activity.activity_id);
        if (goal) addProgress(details.querySelector("summary"), activity, goal);
      }
      section.append(details);
    }
  }

  function budgetPanel(record, estimate = false) {
    const {input, output: {summary}} = record;
    const toCents = value => Math.round(Number(value ?? 0) * 100);
    const budget = toCents(input.budget_php);
    const projected = toCents(estimate ? summary.minimum_cost_php : summary.projected_cost_php);
    const energy = estimate ? summary.minimum_energy_kwh_day : summary.total_energy_kwh_day;
    const multiplier = Number(input.remaining_days) * Number(input.rate_php_per_kwh);
    const baseline = Number(input.fixed_energy_kwh_day ?? 0) + Number(input.committed_energy_kwh_day ?? 0);
    // Use the displayed currency precision so the legend sums to the plotted total.
    const spent = Math.min(projected, toCents(input.incurred_php));
    const fixed = Math.min(projected - spent, toCents(baseline * multiplier));
    const activities = projected - spent - fixed;
    const unspent = Math.max(0, budget - projected);
    const segments = [
      ["Fixed load", fixed, "var(--budget-fixed)"],
      ["Activities", activities, "var(--budget-activities)"],
      ["Already spent", spent, "var(--budget-spent)"],
      ["Unspent budget", unspent, "var(--budget-unspent)"],
    ];
    const section = node("section", null, "panel budget-panel");
    section.append(node("h2", "Where the budget goes"),
      node("p", dailyEnergy(energy) + " · " + money(input.rate_php_per_kwh) + "/kWh", "panel-subtitle"));
    const ring = node("div", null, "budget-ring");
    const total = Math.max(budget, projected);
    const visible = segments.filter(([, amount]) => amount > 0);
    let cumulative = 0;
    const stops = visible.map(([, amount, color], index) => {
      const start = cumulative / total * 100;
      cumulative += amount;
      const end = index === visible.length - 1 ? 100 : cumulative / total * 100;
      return color + " " + start + "% " + end + "%";
    });
    if (stops.length) ring.style.setProperty("--budget-fill", "conic-gradient(" + stops.join(",") + ")");

    const label = node("div", null, "ring-label");
    label.append(node("small", estimate ? "Minimum required cost" : "Projected cost"),
      node("strong", money(projected / 100)), node("span", "Budget " + money(budget / 100)));
    ring.append(label);

    const breakdown = node("div", null, "budget-breakdown");
    function costRow(label, cents, color) {
      const row = node("div", null, "cost-row");
      const caption = node("span");
      if (color) {
        const swatch = node("i");
        swatch.setAttribute("aria-hidden", "true");
        swatch.style.backgroundColor = color;
        if (!cents) swatch.className = "empty-swatch";
        caption.append(swatch);
      }
      caption.append(label);
      row.append(caption, node("strong", money(cents / 100)));
      return row;
    }
    const fixedDetails = fixedCategory(record, true);
    fixedDetails.classList.add("fixed-cost-details");
    const fixedHeading = fixedDetails.querySelector("summary");
    fixedHeading.className = "cost-row";
    fixedHeading.replaceChildren(...costRow(...segments[0]).children, fixedHeading.lastElementChild);
    breakdown.append(fixedDetails);
    for (const segment of segments.slice(1)) breakdown.append(costRow(...segment));
    const over = projected - budget;
    if (over > 0) {
      const overage = costRow("Over budget", over);
      overage.classList.add("total", "tone-negative");
      breakdown.append(overage);
    } else if (total === 0) {
      breakdown.append(node("p", "There is no budget or cost to distribute.", "budget-note"));
    }
    section.append(ring, breakdown);
    return section;
  }

  function metrics(record) {
    const {input, output: {summary}} = record;
    const stats = node("div", null, "stats-grid");
    for (const [label, value, sub, image] of [
      ["Projected cycle cost", money(summary.projected_cost_php),
        "of " + money(input.budget_php) + " budget · " + input.remaining_days + " days", "wallet"],
      ["Activity fulfillment", (100 * summary.hafi).toFixed(2) + "%",
        "HAFI · Essential baseline " + (100 * summary.hafi_floor).toFixed(2) + "%", "chart"],
      ["Budget left", money(input.budget_php - summary.projected_cost_php), "After planned use", "wallet"],
      ["Daily energy", Number(summary.total_energy_kwh_day) + " kWh", money(input.rate_php_per_kwh) + "/kWh", "bolt"],
      ["Essentials", "All met",
        input.activities.filter(activity => Number(activity.essential_hours) > 0).length + " protected activities", "shield"],
    ]) {
      const card = node("section", null, "stat-card");
      const heading = node("div", label, "stat-heading");
      heading.append(icon(image));
      card.append(heading, node("p", value, "stat-number"), node("p", sub, "stat-sub"));
      if (stats.childElementCount < 2) {
        const track = node("div", null, "meter");
        const fill = node("i");
        const ratio = stats.childElementCount ? summary.hafi :
          (Number(input.budget_php) ? summary.projected_cost_php / input.budget_php : 0);
        fill.style.width = Math.min(100, ratio * 100) + "%";
        track.append(fill);
        card.append(track);
      }
      stats.append(card);
    }
    return stats;
  }

  function renderOverview(dashboard, record) {
    const stats = metrics(record);
    const grid = node("div", null, "overview-grid");
    const activityPanel = node("section", null, "panel");
    const heading = node("div", null, "panel-heading");
    const title = node("div");
    title.append(node("h2", "Your daily activity plan"), node("p", "Latest saved allocation", "panel-subtitle"));
    const plan = node("a", "View budget plan", "small-link");
    plan.href = "/v3/plan";
    heading.append(title, plan);
    const legend = node("div", null, "legend");
    for (const [label, style] of [["Allocated hours"], ["Desired hours", "target"], ["Required minimum", "minimum"]]) {
      const item = node("span");
      item.append(node("i", null, style), label);
      legend.append(item);
    }
    activityPanel.append(heading, legend);
    appendActivities(activityPanel, record, true);
    const note = node("div", null, "panel-note");
    note.append(icon("clock"), node("p", "Hours per day, repeated across the period."));
    activityPanel.append(note);
    grid.append(activityPanel, budgetPanel(record));
    const banner = node("section", null, "focus-banner");
    const copy = node("div");
    copy.append(node("h3", "Spending or rates changed?"), node("p", "Update the plan for the rest of your billing cycle."));
    const recovery = node("a", "Explore recovery", "button button-secondary");
    recovery.href = "/v3/recovery";
    banner.append(icon("refresh"), copy, recovery);
    dashboard.replaceChildren(stats, grid, banner);
  }

  function appendPlan(section, record) {
    const {input, output} = record;
    const {summary} = output;
    if (output.status === "FEASIBLE") {
      section.append(metrics(record));
      section.append(node("p", "Budget " + money(input.budget_php) + " · Spent " + money(input.incurred_php)
        + " · " + input.remaining_days + " days left at " + input.rate_php_per_kwh + " ₱/kWh"
        + " · " + (input.interval_minutes ?? 30) + "-minute intervals"));
      const grid = node("div", null, "overview-grid");
      const allocation = node("div", null, "panel");
      allocation.append(node("h2", "Daily allocation"));
      appendActivities(allocation, record, true);
      grid.append(allocation, budgetPanel(record));
      section.append(grid);
      return;
    } else {
      const messages = {
        ESSENTIAL_SHORTFALL: "The remaining budget cannot cover essential activities.",
        BASELINE_ONLY_SHORTFALL: "The remaining budget cannot cover fixed and committed electricity use.",
        AGGREGATE_PHYSICAL_INFEASIBLE: "Available appliance hours cannot cover essential activities.",
        COMPLETED_CYCLE: "This billing cycle is complete.",
        BASELINE_ONLY_FEASIBLE: "Fixed and committed electricity use fits within the budget.",
      };
      section.append(node("p", messages[output.status] || name(output.status), "notice " + output.status));
      if (Number(summary.shortfall_php) > 0) section.append(node("strong", `Additional funds needed: ${money(summary.shortfall_php)}`));
      if (summary.completed_cost_php != null) section.append(node("p", `Final cost ${money(summary.completed_cost_php)}`));
    }
    if (summary.minimum_cost_php != null && summary.minimum_energy_kwh_day != null) {
      section.append(budgetPanel(record, true));
    } else {
      section.append(fixedCategory(record));
    }
  }

  const dashboard = document.getElementById("v3-latest-plan");
  if (dashboard) {
    let record;
    try {
      [record] = readRecords();
    } catch {
      dashboard.querySelector(".panel").replaceChildren(node("h2", "Saved plans are unavailable in this browser."));
    }
    if (record?.output.status === "FEASIBLE") {
      renderOverview(dashboard, record);
    } else if (record) {
      dashboard.querySelector(".panel").replaceChildren(node("h2", "Latest plan"));
      appendPlan(dashboard.querySelector(".panel"), record);
      const actions = node("div", null, "form-actions");
      const link = node("a", "View budget plan", "text-link");
      link.href = "/v3/plan";
      actions.append(link);
      dashboard.querySelector(".panel").append(actions);
    }
  }

  window.KuryenTipidV3Results = {storageKey, readRecords, applianceLabel, fixedAppliances, appendPlan, icon};
})();
