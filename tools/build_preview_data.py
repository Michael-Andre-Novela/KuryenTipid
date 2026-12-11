#!/usr/bin/env python3
"""Build the Phase 4.1 UI fixture from pinned, archived research results.

No optimization is run here. Fraction arithmetic checks the saved allocations,
costs, bounds, HAFI, and shortfalls before emitting browser-readable JSON.
Run with --check to validate without modifying the fixture or source files.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from fractions import Fraction as F
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "web" / "demo-data.js"
SOURCE_COMMIT = "e44024d5db6af9235cdf96141018e043a5e3edb7"
SOURCE_REPO = "https://github.com/Michael-Andre-Novela/KuryenTipid"
# These Git blob IDs pin the source files to SOURCE_COMMIT. Changed archives
# require an explicit provenance update, not silently relabelled old evidence.
SOURCES = {
    "inputs/households.csv": "707f4cc61110790c6aa5a64b09d61322d272d6a9",
    "inputs/activity_methods.csv": "fa9206833340228f6d12c00a2058fc263ea9f340",
    "results/scenarios.csv": "e07f9e6b1317929e14ab362cc8772c247c4dbb72",
    "results/ga_independent_runs.csv": "90a9142d137a615b135963592a4a0cd3a3f5de1f",
    "phase1_results/allocations.jsonl": "69997e526ed65c71a2c9ae4a65317cef222fe840",
    "phase1_results/summary.csv": "2302c98b068b26a7d571ea2a3c03da99b1b4171a",
}
PLAN_TYPES = (
    "full_desired", "moderate_constraint", "tight_constraint", "essential_shortfall"
)
ACTIVITY_NAMES = {
    "cooling": "Cooling", "lighting": "Lighting", "entertainment": "Entertainment",
    "study": "Study", "study_work": "Study & work",
}
DEVICE_NAMES = {"fan": "Electric fan", "led": "LED light", "tv": "Television", "laptop": "Laptop"}
TOL = F(1, 1_000_000)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def close(actual: F, archived: str, label: str) -> None:
    require(bool(archived), f"Missing archived value: {label}")
    require(abs(actual - F(archived)) <= TOL, f"Mismatch: {label}: {actual} vs {archived}")


def read_sources() -> tuple[dict, dict]:
    raw, hashes = {}, {}
    for name, expected in SOURCES.items():
        data = (ROOT / name).read_bytes()
        blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        require(blob == expected, f"Source bytes changed: {name}; review provenance before rebuilding")
        raw[name] = data.decode("utf-8")
        hashes[name] = {"sha256": hashlib.sha256(data).hexdigest(), "gitBlob": blob}
    return raw, hashes


def rows(raw: dict, name: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(raw[name], newline="")))


def metrics(profile: dict, allocation: list[int]) -> tuple[F, F]:
    activities = profile["activities"]
    require(len(allocation) == len(activities), "Wrong allocation dimension")
    energy, fulfillment = F(str(profile["fixedEnergy"])), F(0)
    for activity, gene in zip(activities, allocation):
        require(isinstance(gene, int) and not isinstance(gene, bool), "Noninteger half-hour gene")
        hours = F(gene, 2)
        minimum, target, available = (F(str(activity[k])) for k in ("minHours", "targetHours", "maxHours"))
        require(0 <= minimum <= hours <= target <= available, f"Invalid bounds: {profile['id']}/{activity['id']}")
        energy += F(str(activity["watts"])) * hours / 1000
        fulfillment += hours / target
    return energy, fulfillment / len(activities)


def number(value: F) -> float:
    return float(value)


def rounded_cents(value: F) -> F:
    # Fraction.__round__ implements nearest-even rounding exactly.
    return F(round(value * 100), 100)


def build() -> tuple[bytes, dict]:
    raw, hashes = read_sources()
    households = rows(raw, "inputs/households.csv")
    methods = rows(raw, "inputs/activity_methods.csv")
    scenarios = {r["scenario_id"]: r for r in rows(raw, "results/scenarios.csv")}
    pilot_rows = rows(raw, "results/ga_independent_runs.csv")
    pilot = {r["scenario_id"]: r for r in pilot_rows if r["seed"] == "0"}
    summaries = {
        (r["experiment"], r["scenario"], int(r["overrun_pct"]), int(r["rate_change_pct"]), int(r["cooling_shift_hours"])): r
        for r in rows(raw, "phase1_results/summary.csv")
    }
    grouped = [json.loads(line) for line in raw["phase1_results/allocations.jsonl"].splitlines() if line.strip()]
    counts = {"sourceFiles": len(SOURCES), "profiles": 0, "pilotPlans": 0, "pilotShortfalls": 0, "adaptivePlans": 0, "adaptiveShortfalls": 0}
    profiles = []
    for household in households:
        hid = household["household_id"]
        fixed, rate = F(household["fixed_energy_kwh_per_day"]), F(household["assumed_effective_php_per_kwh"])
        days = int(household["billing_days"])
        require(fixed >= 0 and rate > 0 and days > 0, f"Invalid household parameters: {hid}")
        profile = {
            "id": hid, "name": household["profile"], "fixedEnergy": number(fixed),
            "rate": number(rate), "days": days, "activities": [],
        }
        for row in [m for m in methods if m["household_id"] == hid]:
            if not row["assumed_avg_watts"]:
                require(all(F(row[k]) == 0 for k in ("essential_min_hours_day", "desired_hours_day", "max_method_hours_day")), "Only zero-demand excluded activities may have blank watts")
                continue
            watts = F(row["assumed_avg_watts"])
            minimum, target, available = (F(row[k]) for k in ("essential_min_hours_day", "desired_hours_day", "max_method_hours_day"))
            require(watts > 0 and 0 <= minimum <= target <= available and target > 0, f"Invalid activity: {hid}/{row['activity_id']}")
            require((minimum * 2).denominator == (target * 2).denominator == 1, "Off-grid activity bounds")
            profile["activities"].append({
                "id": row["activity_id"], "name": ACTIVITY_NAMES[row["activity_id"]],
                "device": DEVICE_NAMES[row["device_id"]], "watts": number(watts),
                "minHours": number(minimum), "targetHours": number(target), "maxHours": number(available),
            })
        require(bool(profile["activities"]), "Household has no modeled activities")
        essential = [int(F(str(a["minHours"])) * 2) for a in profile["activities"]]
        emin, floor = metrics(profile, essential)
        profile.update(energyMin=number(emin), hafiFloor=number(floor), plans=[], adaptations=[])
        for kind in PLAN_TYPES:
            sid = f"{hid}_{kind}"
            scenario = scenarios[sid]
            budget, incurred, newrate = (F(scenario[k]) for k in ("budget_php", "incurred_php", "rate_php_per_kwh"))
            remaining = int(scenario["remaining_days"])
            require(remaining > 0 and newrate > 0 and budget >= 0 and incurred >= 0, f"Invalid financial inputs: {sid}")
            shortfall = max(F(0), incurred + remaining * newrate * emin - budget)
            close(shortfall, scenario["shortfall_php"], sid + "/shortfall")
            feasible = shortfall == 0
            require(feasible == (scenario["status"] == "FEASIBLE"), sid + "/status")
            plan = {
                "scenarioId": sid, "type": kind, "budget": number(budget), "incurred": number(incurred),
                "days": remaining, "rate": number(newrate), "status": scenario["status"],
                "allocationHours": None, "hafi": None, "energy": None, "cost": None,
                "shortfall": number(shortfall), "initialHafi": None, "repairOnlyHafi": None,
                "firstGeneration": None, "seed": None,
            }
            if feasible:
                run = pilot[sid]
                genes = json.loads(run["allocation_half_hours"])
                energy, hafi = metrics(profile, genes)
                cost = incurred + remaining * newrate * energy
                require(cost <= budget, sid + "/budget")
                require(run["essential_protected"] == run["within_budget"] == "True", sid + "/archived flags")
                for value, key in ((energy, "daily_kwh"), (hafi, "hafi"), (cost, "projected_total_php"), (floor, "hafi_floor")):
                    close(value, run[key], sid + "/" + key)
                plan.update(
                    allocationHours=[gene / 2 for gene in genes], hafi=number(hafi), energy=number(energy), cost=number(cost),
                    initialHafi=float(run["init_best_hafi"]), repairOnlyHafi=float(run["repair_only_hafi"]),
                    firstGeneration=int(run["first_gen_at_final"]), seed=0,
                )
                counts["pilotPlans"] += 1
            else:
                require(sid not in pilot, "A shortfall must not contain a GA output")
                counts["pilotShortfalls"] += 1
            profile["plans"].append(plan)

        moderate_sid = f"{hid}_moderate_constraint"
        moderate = next(p for p in profile["plans"] if p["scenarioId"] == moderate_sid)
        old_genes = json.loads(pilot[moderate_sid]["allocation_half_hours"])
        old_energy, old_hafi = metrics(profile, old_genes)
        budget = F(scenarios[moderate_sid]["budget_php"])
        joint_records = [g for g in grouped if g[0] == "joint" and g[1] == moderate_sid]
        require(len(joint_records) == 9, "Expected exactly nine archived joint scenarios per profile")
        for experiment, sid, overrun, change, cooling_shift, groups in joint_records:
            require(cooling_shift == 0 and overrun in (0, 10, 20) and change in (-20, 0, 20), "Unexpected adaptive scenario")
            seed_zero = [allocation for mask, allocation in groups if mask & 1]
            require(len(seed_zero) == 1, "Seed zero must occur in exactly one allocation group")
            genes = seed_zero[0]
            remaining = 15
            incurred = rounded_cents(15 * rate * old_energy * (1 + F(overrun, 100)))
            newrate = rate * (1 + F(change, 100))
            continued = incurred + remaining * newrate * old_energy
            shortfall = max(F(0), incurred + remaining * newrate * emin - budget)
            summary = summaries[(experiment, sid, overrun, change, cooling_shift)]
            require((genes is None) == (shortfall > 0), "Shortfall status disagrees with archived allocation")
            close(shortfall, summary["shortfall"], sid + "/joint-shortfall")
            close(old_hafi, summary["initial_hafi"], sid + "/joint-initial-HAFI")
            adaptation = {
                "scenarioId": sid, "overrunPercent": overrun, "rateChangePercent": change,
                "budget": number(budget), "incurred": number(incurred), "days": remaining, "rate": number(newrate),
                "status": "ESSENTIAL_SHORTFALL" if genes is None else "FEASIBLE", "seed": 0, "gaSeed": None if genes is None else 10000,
                "oldAllocationHours": [g / 2 for g in old_genes], "oldHafi": number(old_hafi), "oldEnergy": number(old_energy),
                "continueCost": number(continued), "allocationHours": None, "hafi": None, "energy": None, "cost": None,
                "shortfall": number(shortfall),
            }
            if genes is not None:
                energy, hafi = metrics(profile, genes)
                cost = incurred + remaining * newrate * energy
                require(cost <= budget, "Adaptive plan exceeds budget")
                close(hafi, summary["hafi"], sid + "/joint-HAFI")
                close(cost, summary["cost"], sid + "/joint-cost")
                require(int(summary["feasible"]) == 30 and int(summary["shortfalls"]) == 0, "Mixed archived feasibility")
                adaptation.update(allocationHours=[g / 2 for g in genes], hafi=number(hafi), energy=number(energy), cost=number(cost))
                counts["adaptivePlans"] += 1
            else:
                require(summary["hafi"] == summary["cost"] == "" and int(summary["shortfalls"]) == 30, "Shortfall must not display a plan")
                counts["adaptiveShortfalls"] += 1
            profile["adaptations"].append(adaptation)

        comparison = summaries[("ration", moderate_sid, 0, 0, 0)]
        close(old_hafi, comparison["hafi"], moderate_sid + "/comparison")
        profile["comparison"] = {"hafi": number(old_hafi), "baselineHafi": float(comparison["baseline_hafi"])}
        profiles.append(profile)
        counts["profiles"] += 1

    require(counts == {"sourceFiles": 6, "profiles": 3, "pilotPlans": 9, "pilotShortfalls": 3, "adaptivePlans": 20, "adaptiveShortfalls": 7}, "Unexpected preview coverage")
    payload = {
        "schemaVersion": 1, "synthetic": True, "sourceCommit": SOURCE_COMMIT,
        "provenance": {
            "repository": SOURCE_REPO,
            "sourceHashes": hashes,
            "selection": "Pilot seed 0; adaptive original seed 0 (GA seed 10000 when feasible).",
            "interpretation": "Saved results from illustrative synthetic research profiles; no live GA is run by this preview.",
            "precision": "Plan metrics recomputed with rational arithmetic. Initial/repair-only diagnostics retain the archived six-decimal reporting precision.",
            "validation": counts,
        },
        "profiles": profiles,
    }
    text = "// Generated by tools/build_preview_data.py; do not edit manually.\n"
    text += "// Saved synthetic research results, not a live optimization service.\n"
    text += "window.KURYENTIPID_DEMO = " + json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + ";\n"
    return text.encode("utf-8"), counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check archived inputs and fixture bytes without writing")
    args = parser.parse_args()
    expected, counts = build()
    if args.check:
        require(OUTPUT.exists() and OUTPUT.read_bytes() == expected, "Preview fixture is missing or stale; run python tools/build_preview_data.py")
        verb = "Verified"
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(expected)
        verb = "Generated"
    print(f"{verb} web/demo-data.js: " + ", ".join(f"{key}={value}" for key, value in counts.items()))


if __name__ == "__main__":
    main()
