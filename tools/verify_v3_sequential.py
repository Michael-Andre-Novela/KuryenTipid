"""Verify the published Step 4 ledgers using independent rational arithmetic."""
import argparse
from collections import Counter
from fractions import Fraction as F
import gzip
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

DEFAULT_ARCHIVE = Path("v3_results/sequential")


def q(value):
    return F(value["numerator"], value["denominator"]) if isinstance(value, dict) else F(value)


def read_ledgers(directory):
    compressed = directory / "trajectories.jsonl.gz"
    if compressed.exists():
        with gzip.open(compressed, "rt", encoding="utf-8") as stream:
            return [json.loads(line) for line in stream]
    return [json.loads(line) for line in (directory / "trajectories.jsonl").read_text().splitlines()]


def capacity(raw):
    return {a["appliance_id"]: 2 * (F(a["available_hours_per_unit"]) * a["quantity"]
                                   - F(a["reserved_device_hours"])) for a in raw["appliances"]}


def baseline(raw):
    return F(raw["fixed_energy_kwh_day"]) + F(raw["committed_energy_kwh_day"])


def minimum_energy(raw):
    """Enumerate method splits up to each activity's essential duration."""
    choices = []
    for activity in raw["activities"]:
        need = int(2 * F(activity["essential_hours"]))
        methods = [m for m in raw["methods"] if m["approved"] and m["activity_id"] == activity["activity_id"]]
        ranges = [range(min(need, int(2 * F(m["max_hours_day"]))) + 1) for m in methods]
        choices.append([tuple(zip(methods, counts)) for counts in product(*ranges) if sum(counts) == need])
    caps = capacity(raw)
    best = None
    for assignment in product(*choices):
        used = Counter()
        energy = baseline(raw)
        for splits in assignment:
            for method, units in splits:
                used[method["appliance_id"]] += units
                energy += F(method["average_watts"]) * units / 2000
        if all(used[device] <= available for device, available in caps.items()):
            best = energy if best is None else min(best, energy)
    return best


def verify_plan(raw, activities, methods, plan):
    activity, device = Counter(), Counter()
    energy = baseline(raw)
    allocations = plan["decoded"]["allocation_units"]
    assert len(dict(allocations)) == len(allocations)
    for key, units in allocations:
        method = methods[key]
        assert type(units) is int and 0 <= units <= 2 * F(method["max_hours_day"])
        assert method["approved"] or units == 0
        activity[method["activity_id"]] += units
        device[method["appliance_id"]] += units
        energy += F(method["average_watts"]) * units / 2000
    assert plan["units"] == [activity[a["activity_id"]] for a in activities]
    assert all(2 * F(a["essential_hours"]) <= activity[a["activity_id"]] <= 2 * F(a["desired_hours"])
               for a in activities)
    assert all(device[key] <= available for key, available in capacity(raw).items())
    hafi = sum(F(activity[a["activity_id"]], 2) / F(a["desired_hours"]) for a in activities) / len(activities)
    assert q(plan["decoded"]["total_energy_kwh"]) == energy and q(plan["decoded"]["hafi"]) == hafi
    return energy, hafi


def verify_summary(directory, rows):
    summary = json.loads((directory / "summary.json").read_text())
    assert summary["trajectories"] == len(rows)
    assert summary["optimizer_calls"] == len({entry["optimizer_id"] for row in rows
                                             for entry in row["ledger"] if "optimizer_id" in entry})
    def case(row):
        return tuple(row[key] for key in ("profile", "path", "policy"))

    groups = {case(group): group for group in summary["groups"]}
    assert len(groups) == len(summary["groups"])
    assert groups.keys() == {case(row) for row in rows}
    for key, group in groups.items():
        members = [row for row in rows if case(row) == key]
        finished = [row for row in members if row["status"] == "COMPLETED"]
        assert group["completed"] == len(finished)
        assert group["truncated"] == len(members) - len(finished)
        assert group["terminal_breaches"] == sum(row["terminal_breach"] for row in finished)
        for field, flag in (("projected_breaches", "projected_breach"),
                            ("immediate_recoveries", "immediate_recovery")):
            assert group[field] == sum(entry.get(flag, False) for row in members for entry in row["ledger"])
        for field, metric in (("mean_completed_cost", "accrued_cost"), ("mean_completed_hafi", "mean_hafi")):
            if finished:
                assert q(group[field]) == sum(q(row[metric]) for row in finished) / len(finished)
            else:
                assert group[field] is None
    catalog = directory / "catalog_trajectories.json"
    if catalog.exists():
        assert json.loads(catalog.read_text()) == [row for row in rows if row["profile"] == "catalog"]


def verify(directory):
    manifest = directory / "provenance.json"
    if manifest.exists():
        for filename, expected in json.loads(manifest.read_text())["output_sha256"].items():
            assert sha256((directory / filename).read_bytes()).hexdigest() == expected, filename
    design = json.loads((directory / "design.json").read_text())
    rows = read_ledgers(directory)
    minimum = {profile: minimum_energy(raw) for profile, raw in design["inputs"].items()}
    keys, starts, responses = set(), {}, {}
    terminal_day = design["cycle_days"]
    checkpoints = design["checkpoints"]
    interval_ends = dict(zip(checkpoints, checkpoints[1:] + [terminal_day]))
    for row in rows:
        profile, seed, path, policy = key = tuple(row[k] for k in ("profile", "seed", "path", "policy"))
        assert key not in keys
        keys.add(key)
        raw = design["inputs"][profile]
        activities = sorted(raw["activities"], key=lambda a: a["activity_id"])
        methods = {m["method_id"]: m for m in raw["methods"]}
        targets = [2 * F(a["desired_hours"]) for a in activities]
        budget = F(raw["budget_php"])
        spent = score = F(0)
        days = 0
        previous = None
        for entry in row["ledger"]:
            assert entry["day"] == days and entry["prior_plan"] == previous
            adjustment = F(round(budget * F(design["expense_fraction_at_days_10_and_20"]), 2)) if path == "expense" and days else 0
            rate = F(raw["rate_php_per_kwh"])
            if path == "rate" and days in (10, 20):
                rate *= F(design[f"rate_multiplier_day_{days}"])
            spent += adjustment
            remaining = terminal_day - days
            assert (q(entry["incurred"]), q(entry["rate"]), q(entry["unexpected_expense"])) == (spent, rate, adjustment)
            diagnostic = entry["diagnostic"]
            assert minimum[profile] is not None, profile
            essential_cost = spent + remaining * rate * minimum[profile]
            assert q(diagnostic["minimum_energy_kwh"]) == minimum[profile]
            assert q(diagnostic["minimum_cost_php"]) == essential_cost
            continuation = None
            if previous is not None:
                continuation = spent + remaining * rate * q(previous["decoded"]["total_energy_kwh"])
                assert q(entry["continuation_cost"]) == continuation
            if "plan" not in entry:
                assert entry is row["ledger"][-1]
                assert row["status"] == diagnostic["status"] == "ESSENTIAL_SHORTFALL"
                assert essential_cost > budget and q(diagnostic["shortfall_php"]) == essential_cost - budget
                break
            assert essential_cost <= budget and diagnostic["status"] == "FEASIBLE"
            plan = entry["plan"]
            if not days:
                assert starts.setdefault((profile, seed), plan) == plan
            elif days == 10 and policy != "static":
                assert responses.setdefault((profile, seed, path), plan) == plan
            updated = days in design["policies"][policy]
            assert ("optimizer_id" in entry) == updated
            if not updated:
                assert plan == previous
            energy, hafi = verify_plan(raw, activities, methods, plan)
            if previous is not None:
                old_methods = dict(previous["decoded"]["allocation_units"])
                new_methods = dict(plan["decoded"]["allocation_units"])
                activity_change = sum(abs(a - b) / target
                                      for a, b, target in zip(previous["units"], plan["units"], targets)) / len(targets)
                method_change = sum(abs(old_methods.get(m, 0) - new_methods.get(m, 0)) for m in methods) / sum(targets)
                assert q(entry["plan_change"]["activity"]) == activity_change
                assert q(entry["plan_change"]["method"]) == method_change
            projected = spent + remaining * rate * energy
            assert q(entry["projected_cost"]) == projected and q(entry["daily_charge"]) == rate * energy
            assert entry["projected_breach"] == (projected > budget)
            assert entry["immediate_recovery"] == (continuation is not None and continuation > budget >= projected)
            assert not updated or projected <= budget
            interval = interval_ends[days] - days
            spent += interval * rate * energy
            score += interval * hafi
            days += interval
            previous = plan
        assert days == row["completed_days"] and q(row["accrued_cost"]) == spent
        assert (q(row["mean_hafi"]) if days else row["mean_hafi"]) == (score / days if days else None)
        assert row["terminal_breach"] == (spent > budget if days == terminal_day else None)
        assert (row["status"] == "COMPLETED") == (days == terminal_day)
    expected = {(profile, seed, path, policy) for profile in design["inputs"]
                for seed in design["catalog_seeds" if profile == "catalog" else "core_seeds"]
                for path in design["paths"] for policy in design["policies"]}
    assert keys == expected
    outages = json.loads((directory / "outages.json").read_text())
    outage_keys, distinct = set(), set()
    for row in outages:
        profile, seed = row["profile"], row["seed"]
        key = profile, seed
        assert key not in outage_keys and not row["old_plan_executable"]
        outage_keys.add(key)
        raw = design["inputs"][profile]
        unavailable = [dict(a, available_hours_per_unit="0") if a["appliance_id"] == "laptop" else a
                       for a in raw["appliances"]]
        initial = starts[key]
        assert any(n > 0 and m in {method["method_id"] for method in raw["methods"]
                                  if method["appliance_id"] == "laptop"}
                   for m, n in initial["decoded"]["allocation_units"])
        incurred = 10 * q(initial["decoded"]["total_energy_kwh"]) * F(raw["rate_php_per_kwh"])
        assert q(row["incurred"]) == incurred
        assert minimum_energy(dict(raw, appliances=unavailable)) is None
        assert row["diagnostic"]["status"] == "AGGREGATE_PHYSICAL_INFEASIBLE"
        state = profile, incurred
        assert row["reused"] == (state in distinct)
        distinct.add(state)
    assert outage_keys == {(profile, seed) for profile in ("H02", "H03") for seed in design["core_seeds"]}
    verify_summary(directory, rows)
    return len(keys), len(outage_keys)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run verification without Python optimization; assertions must be enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    counts = verify(parser.parse_args().archive)
    print(f"Verified {counts[0]} trajectory ledgers and {counts[1]} outage diagnostics.")
