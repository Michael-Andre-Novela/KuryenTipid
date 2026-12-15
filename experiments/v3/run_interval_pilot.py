"""Compare duration intervals on eight archived household cases.

Run from the repository root with python -m experiments.v3.run_interval_pilot.
JSON Lines go to stdout. Runtime includes search and verification but excludes
enumeration. The seed and proposal budgets match across intervals.
"""

from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
import json
from pathlib import Path

from experiments.v3.reference import enumerate_reference
from kuryentipid_v3.model import parse_scenario
from kuryentipid_v3.search import run_search


ROOT = Path(__file__).resolve().parents[2]
CASES = (
    "h01-tight-none", "h01-moderate-none",
    "h02-tight-binding-extended", "h02-moderate-binding-extended",
    "h03-tight-binding-extended", "h03-moderate-binding-extended",
    "h03-moderate-loose-extended", "h03-full_desired-loose-extended",
)


def run_case(job):
    raw, minutes = job
    scenario = parse_scenario(dict(raw, interval_minutes=minutes))
    exact = enumerate_reference(scenario)
    if exact.optimum_fitness is None or exact.best_units is None:
        raise RuntimeError(f"{scenario.scenario_id}: {exact.status} {exact.error}")
    hafi, negative_energy = exact.optimum_fitness
    cost = scenario.incurred_php - negative_energy * scenario.remaining_days * scenario.rate_php_per_kwh
    runs = []
    for seed in range(10):
        run = run_search(scenario, seed=seed)
        if run.final_best is None or not run.validated:
            raise RuntimeError(f"{scenario.scenario_id}, seed {seed}: {run.error}")
        if run.final_best.fitness > exact.optimum_fitness:
            raise RuntimeError("GA result exceeds the exhaustive reference")
        decoded = run.final_best.decoded
        runs.append({
            "seed": seed,
            "hafi": str(decoded.hafi),
            "energy_kwh_day": str(decoded.total_energy_kwh),
            "projected_cost_php": str(decoded.projected_cost_php),
            "seconds": run.work.elapsed_seconds,
            "proposals": run.work.configured_proposal_budget,
            "exact": run.final_best.fitness == exact.optimum_fitness,
        })
    return {
        "case": scenario.scenario_id,
        "interval_minutes": minutes,
        "scenario_sha256": scenario.fingerprint,
        "vectors": exact.total_vectors,
        "exact_hafi": str(hafi),
        "exact_energy_kwh_day": str(-negative_energy),
        "exact_projected_cost_php": str(cost),
        "activity_hours": {
            activity.activity_id: str(units * scenario.unit_hours)
            for activity, units in zip(scenario.activities, exact.best_units)
        },
        "runs": runs,
    }


def main():
    manifest = json.loads((ROOT / "inputs/v3/core_manifest.json").read_text())
    archived = {}
    with (ROOT / "v3_results/core/references.jsonl").open() as source:
        for row in map(json.loads, source):
            archived[row["scenario_id"]] = row["reference"]["optimum_fitness"]
    jobs = [(manifest["scenarios"][case], minutes) for case in CASES for minutes in (30, 15)]
    with ProcessPoolExecutor(max_workers=2) as pool:
        half_hour = None
        for result in pool.map(run_case, jobs):
            objective = (Fraction(result["exact_hafi"]), -Fraction(result["exact_energy_kwh_day"]))
            if result["interval_minutes"] == 30:
                reference = archived[result["case"]]
                if objective != tuple(Fraction(x["numerator"], x["denominator"]) for x in reference):
                    raise RuntimeError(f"{result['case']} differs from the archived reference")
                half_hour = objective
            elif objective < half_hour:
                raise RuntimeError(f"{result['case']} lost an objective attainable on the 30-minute grid")
            print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
