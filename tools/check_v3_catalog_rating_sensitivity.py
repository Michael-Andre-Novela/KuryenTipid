"""Read-only exact fixed-plan costing check; NOT an optimizer or a rerun."""
import argparse
import hashlib
import json
from fractions import Fraction as F
from pathlib import Path

def value(q):
    return F(q["numerator"], q["denominator"])

def money(x):
    assert (x * 100).denominator == 1, x
    cents = int(x * 100)
    return f"{cents // 100}.{cents % 100:02d}"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("."))
    args = parser.parse_args()
    inp_path = args.repo / "inputs/v3/catalog_household.json"
    ledger_path = args.repo / "v3_results/sequential/catalog_trajectories.json"
    inp, runs = [json.loads(p.read_text()) for p in (inp_path, ledger_path)]
    watts = {m["method_id"]: F(m["average_watts"]) for m in inp["methods"]}
    fixed = F(inp["fixed_energy_kwh_day"])
    budget = F(inp["budget_php"])
    assert watts["cooling_aircon"] == 465 and fixed == F("0.54")
    assert budget == 650 and inp["remaining_days"] == 30 and F(inp["incurred_php"]) == 0
    assert F(inp["committed_energy_kwh_day"]) == 0
    cases = {"archived": (F(465), F("0.54")),
             "doe_ac_only": (F(460), F("0.54")),
             "manufacturer_refrigerator_only": (F(465), F("0.47")),
             "both_alternative_ratings": (F(460), F("0.47"))}
    assert len(runs) == 9
    assert {(r["path"], r["policy"], r["seed"]) for r in runs} == {
        (path, policy, 0) for path in ("control", "rate", "expense")
        for policy in ("static", "once", "repeated")}
    rows = []
    checkpoints = 0
    for r in runs:
        assert r["status"] == "COMPLETED" and r["completed_days"] == 30
        assert [e["day"] for e in r["ledger"]] == [0, 10, 20]
        totals = {key: F(0) for key in cases}
        ac_hours = []
        for index, e in enumerate(r["ledger"]):
            checkpoints += 1
            start = e["day"]
            end = r["ledger"][index+1]["day"] if index+1 < len(r["ledger"]) else r["completed_days"]
            days = end - start
            rate, expense = value(e["rate"]), value(e["unexpected_expense"])
            assert totals["archived"] + expense == value(e["incurred"])
            units = dict(e["plan"]["decoded"]["allocation_units"])
            assert set(units) == set(watts) and all(isinstance(v, int) and v >= 0 for v in units.values())
            hours = {key: F(n, 2) for key, n in units.items()}
            ac = hours["cooling_aircon"]
            ac_hours.append(str(ac))
            # Replay energy from the archived method allocations; no optimization.
            base_energy = fixed + sum(watts[key] * h / 1000 for key, h in hours.items())
            assert base_energy == value(e["plan"]["decoded"]["total_energy_kwh"])
            assert base_energy * rate == value(e["daily_charge"])
            for key, (new_ac, new_fixed) in cases.items():
                energy = base_energy + new_fixed - fixed + (new_ac - watts["cooling_aircon"]) * ac / 1000
                totals[key] += expense + days * rate * energy
        assert totals["archived"] == value(r["accrued_cost"])
        assert (totals["archived"] > budget) == r["terminal_breach"]
        rows.append({"path": r["path"], "policy": r["policy"], "seed": r["seed"],
                     "ac_hours_per_day_by_interval": ac_hours,
                     "cycle_cost_php": {key: money(v) for key, v in totals.items()},
                     "within_budget": {key: v <= budget for key, v in totals.items()}})
    print(json.dumps({"status": "PASS",
        "scope": "Fixed-plan arithmetic only: no reoptimization, no behavioral or field validation.",
        "archived_input_hashes": {str(p.relative_to(args.repo)): hashlib.sha256(p.read_bytes()).hexdigest() for p in (inp_path, ledger_path)},
        "cases": {key: {"ac_watts": str(ac), "fixed_refrigerator_kwh_day": str(fridge)} for key, (ac, fridge) in cases.items()},
        "trajectories": len(rows), "checkpoint_allocations": checkpoints,
        "budget_php": money(budget), "results": rows}, indent=2, sort_keys=True))
if __name__ == "__main__":
    main()
