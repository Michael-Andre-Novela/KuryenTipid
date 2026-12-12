"""Run the V3 sequential experiment from the repository root."""
import argparse
from decimal import Decimal
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess

from kuryentipid_v3.cli import _exact_json
from kuryentipid_v3.decoder import precheck
from kuryentipid_v3.model import parse_scenario
from kuryentipid_v3.search import SearchSettings, run_search



def decimal(value):
    number = Decimal(value.numerator) / Decimal(value.denominator)
    if F(number) != value:
        raise ValueError("Ledger amount has no exact decimal encoding")
    return format(number, "f")


def write(output, name, data):
    path = output / name
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(_exact_json(data), indent=2) + "\n")
    temporary.replace(path)


def change(previous, current, scenario):
    left = dict(previous.decoded.allocation_units)
    right = dict(current.decoded.allocation_units)
    return {
        "activity": sum(F(abs(a-b), item.target_units)
                        for a, b, item in zip(previous.units, current.units, scenario.activities)) / len(current.units),
        "method": F(sum(abs(left[k]-right[k]) for k in left),
                    sum(item.target_units for item in scenario.activities)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="A new directory for the rerun.")
    output = parser.parse_args().output
    input_paths = (Path("inputs/v3/core_manifest.json"), Path("inputs/v3/catalog_household.json"))
    catalog = json.loads(input_paths[0].read_text())
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], text=True).strip())
    inputs = {cell["household_id"]: catalog["scenarios"][cell["scenario_id"]]
              for cell in catalog["cells"] if cell["budget_level"] == "moderate"
              and cell["model"] == "extended" and cell["capacity_regime"] != "loose"}
    inputs["catalog"] = json.loads(input_paths[1].read_text())
    output.mkdir(parents=True, exist_ok=False)
    write(output, "design.json", {"inputs": inputs, "cycle_days": 30, "checkpoints": [0, 10, 20],
          "core_seeds": list(range(10)), "catalog_seeds": [0], "paths": ["control", "rate", "expense"],
          "policies": {"static": [0], "once": [0, 10], "repeated": [0, 10, 20]},
          "rate_multiplier_day_10": "1.2", "rate_multiplier_day_20": "1",
          "expense_fraction_at_days_10_and_20": "0.05", "rounding": "half-even cents"})
    cache = {}
    trajectories = []
    outages = []
    with (output / "trajectories.jsonl.tmp").open("w") as stream:
        for profile, raw in inputs.items():
            budget, base_rate = F(raw["budget_php"]), F(raw["rate_php_per_kwh"])
            expense = F(round(budget / 20, 2))
            for seed in range(1 if profile == "catalog" else 10):
                initial = None
                for path in ("control", "rate", "expense"):
                    for policy, updates in (("static", {0}), ("once", {0, 10}), ("repeated", {0, 10, 20})):
                        ledger = []
                        spent = delivered = F(0)
                        completed = 0
                        plan = None
                        status = "COMPLETED"
                        for day in (0, 10, 20):
                            rate = base_rate * (F(6, 5) if path == "rate" and day == 10 else 1)
                            adjustment = expense if path == "expense" and day else F(0)
                            spent += adjustment
                            scenario = parse_scenario(dict(raw, incurred_php=decimal(spent),
                                                          remaining_days=30-day, rate_php_per_kwh=decimal(rate)))
                            diagnostic = precheck(scenario)
                            entry = dict(day=day, rate=rate, unexpected_expense=adjustment,
                                         incurred=spent, input_sha256=scenario.fingerprint,
                                         diagnostic=diagnostic, prior_plan=plan)
                            ledger.append(entry)
                            if plan:
                                entry["continuation_cost"] = spent + (30-day)*rate*plan.decoded.total_energy_kwh
                            if diagnostic.status != "FEASIBLE":
                                if diagnostic.status not in ("ESSENTIAL_SHORTFALL", "AGGREGATE_PHYSICAL_INFEASIBLE"):
                                    raise RuntimeError(diagnostic)
                                status = diagnostic.status
                                break
                            if day in updates:
                                key = (scenario.fingerprint, seed)
                                entry["optimizer_reused"] = key in cache
                                entry["optimizer_id"] = f"{key[0]}:{seed}"
                                if key not in cache:
                                    result = run_search(scenario, seed=seed)
                                    if result.status != "FEASIBLE" or not result.validated:
                                        raise RuntimeError(result.error or result.status)
                                    cache[key] = result.final_best
                                replacement = cache[key]
                                if plan:
                                    entry["plan_change"] = change(plan, replacement, scenario)
                                plan = replacement
                            else:
                                entry["plan_change"] = change(plan, plan, scenario)
                            if day == 0:
                                initial = plan
                            energy = plan.decoded.total_energy_kwh
                            entry.update(plan=plan, projected_cost=spent+(30-day)*rate*energy,
                                         daily_charge=rate*energy)
                            entry["projected_breach"] = entry["projected_cost"] > budget
                            entry["immediate_recovery"] = entry.get("continuation_cost", F(0)) > budget >= entry["projected_cost"]
                            spent += 10*rate*energy
                            delivered += 10*plan.decoded.hafi
                            completed += 10
                        row = dict(profile=profile, seed=seed, path=path, policy=policy, status=status,
                                   completed_days=completed, accrued_cost=spent,
                                   terminal_breach=(spent > budget if completed == 30 else None),
                                   mean_hafi=delivered/completed if completed else None, ledger=ledger)
                        stream.write(json.dumps(_exact_json(row), separators=(",", ":"))+"\n")
                        trajectories.append(row)
                if profile in ("H02", "H03"):
                    appliances = [dict(a, available_hours_per_unit="0") if a["appliance_id"] == "laptop"
                                  else a for a in raw["appliances"]]
                    spent = initial.decoded.total_energy_kwh*10*base_rate
                    state = parse_scenario(dict(raw, appliances=appliances, incurred_php=decimal(spent), remaining_days=20))
                    diagnostic = precheck(state)
                    if diagnostic.status != "AGGREGATE_PHYSICAL_INFEASIBLE":
                        raise RuntimeError(diagnostic)
                    reused = any(x["input_sha256"] == state.fingerprint for x in outages)
                    outages.append(dict(profile=profile, seed=seed, incurred=spent,
                                        input_sha256=state.fingerprint, reused=reused,
                                        old_plan_executable=False, diagnostic=diagnostic))
            print(profile, len(trajectories), len(cache), flush=True)
    (output/"trajectories.jsonl.tmp").replace(output/"trajectories.jsonl")
    write(output, "outages.json", outages)
    groups = []
    for profile in inputs:
        for path in ("control", "rate", "expense"):
            for policy in ("static", "once", "repeated"):
                rows = [r for r in trajectories if (r["profile"],r["path"],r["policy"]) == (profile,path,policy)]
                finished = [r for r in rows if r["completed_days"] == 30]
                groups.append(dict(profile=profile, path=path, policy=policy, completed=len(finished),
                                   truncated=len(rows)-len(finished), terminal_breaches=sum(r["terminal_breach"] for r in finished),
                                   projected_breaches=sum(sum(e.get("projected_breach", False) for e in r["ledger"]) for r in rows),
                                   immediate_recoveries=sum(sum(e.get("immediate_recovery", False) for e in r["ledger"]) for r in rows),
                                   mean_completed_cost=sum(r["accrued_cost"] for r in finished)/len(finished) if finished else None,
                                   mean_completed_hafi=sum(r["mean_hafi"] for r in finished)/len(finished) if finished else None))
    write(output, "summary.json", {"trajectories": len(trajectories), "optimizer_calls": len(cache), "groups": groups})
    write(output, "provenance.json", {
        "run_source_commit": revision,
        "working_tree_dirty_at_start": dirty,
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "dependencies": "Python standard library"},
        "settings": vars(SearchSettings()),
        "input_sha256": {str(p): sha256(p.read_bytes()).hexdigest() for p in input_paths},
        "output_sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(output.iterdir())},
    })


if __name__ == "__main__":
    main()
