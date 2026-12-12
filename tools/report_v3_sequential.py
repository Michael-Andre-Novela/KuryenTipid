"""Render the Step 4 case and checkpoint tables from verified trajectory data."""
import argparse
from collections import defaultdict
from statistics import median
from pathlib import Path

from tools.verify_v3_sequential import DEFAULT_ARCHIVE, q, read_ledgers, verify


def cell(values, scale=1, signed=False):
    """Median and full observed range over solver seeds."""
    if not values:
        return "—"
    spec = "+.2f" if signed else ".2f"
    middle, low, high = (format(float(value * scale), spec)
                         for value in (median(values), min(values), max(values)))
    return middle if low == high else f"{middle} [{low}, {high}]"


def print_report(rows):
    cases = defaultdict(list)
    checkpoints = defaultdict(list)
    for row in rows:
        if row["profile"] == "catalog":
            continue
        profile, path, policy = (row[key] for key in ("profile", "path", "policy"))
        cases[profile, path, policy].append(row)
        # The repeated policy shares its day 10 response with the once policy.
        if policy == "repeated":
            for entry in row["ledger"]:
                if entry["day"] in (10, 20):
                    checkpoints[profile, path, entry["day"]].append(entry)

    print("## Completion and simulated fulfillment by case\n")
    print("Each policy starts with ten trajectories per profile and event path. "
          "The cells give completions / terminal breaches among completions / median completed-cycle HAFI (%). "
          "Brackets show the minimum and maximum over solver seeds when the values differ. "
          "The remainder of each group stopped at an essential shortfall. A dash indicates no completed cycles.\n")
    print("| Profile | Path | Static | One update | Repeated updates |")
    print("|---|---|---|---|---|")
    case_keys = sorted({key[:2] for key in cases})
    for profile, path in case_keys:
        outcome = []
        for policy in ("static", "once", "repeated"):
            finished = [r for r in cases[profile, path, policy] if r["status"] == "COMPLETED"]
            breaches = sum(r["terminal_breach"] for r in finished)
            hafi = cell([q(r["mean_hafi"]) for r in finished], scale=100)
            outcome.append(f"{len(finished)} / {breaches} / {hafi}")
        print("| " + " | ".join([profile, path, *outcome]) + " |")

    print("\n### Fulfillment before a shortfall\n")
    print("These values cover observed days only. Each row groups truncated traces by case, policy, "
          "and completed days. They are reported separately from completed cycles.\n")
    print("| Profile | Path | Policy | Completed days | Truncated traces | Observed HAFI (%) |")
    print("|---|---|---|---:|---:|---:|")
    for (profile, path, policy), members in sorted(cases.items()):
        by_days = defaultdict(list)
        for row in members:
            if row["status"] != "COMPLETED":
                by_days[row["completed_days"]].append(row["mean_hafi"])
        for days, values in sorted(by_days.items()):
            hafi = cell([q(value) for value in values if value is not None], scale=100)
            print(f"| {profile} | {path} | {policy} | {days} | {len(values)} | {hafi} |")
    print()

    print("## Paired checkpoint comparisons\n")
    print("Each comparison uses the same prior plan, incurred expense, and checkpoint rate. "
          "Deltas are recalculated minus continuation. The cost delta covers the projected cycle. The HAFI delta covers the plans for the remaining days. "
          "Activity and appliance changes are percentages of the protocol's normalized change measures. "
          "Values are medians and observed ranges over solver seeds. The day 10 comparison is shared by both adaptive policies and appears once here.\n")
    print("| Profile | Path | Day | Replans / shortfalls | Immediate recoveries | Δ projected cost (PHP) | Δ plan HAFI (pp) | Activity change (%) | Appliance assignment change (%) |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for (profile, path, day), entries in sorted(checkpoints.items()):
        plans = [e for e in entries if "plan" in e]
        costs = [q(e["projected_cost"]) - q(e["continuation_cost"]) for e in plans]
        hafi = [q(e["plan"]["decoded"]["hafi"]) - q(e["prior_plan"]["decoded"]["hafi"]) for e in plans]
        activity = [q(e["plan_change"]["activity"]) for e in plans]
        methods = [q(e["plan_change"]["method"]) for e in plans]
        count = sum(e["immediate_recovery"] for e in plans)
        print(f"| {profile} | {path} | {day} | {len(plans)} / {len(entries) - len(plans)} | {count} | "
              f"{cell(costs, signed=True)} | {cell(hafi, 100, signed=True)} | {cell(activity, 100)} | {cell(methods, 100)} |")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run this report without Python optimization so verification is enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    arguments = parser.parse_args()
    verify(arguments.archive)
    print_report(read_ledgers(arguments.archive))
