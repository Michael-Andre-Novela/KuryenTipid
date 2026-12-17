# KuryenTipid V3 — Results interpretation and evidence map

## Scope

Reviewed against the pushed Step 4 manuscript at commit `24028a122fd05ca91f8ea8a6cd84cc8404ff8cf9`. This is a reaggregation of archived synthetic experimental evidence, not new experimental runs, data collection, or a change to the optimization engine. Exact attainment means agreement in both lexicographic objective components (HAFI first, energy second).

## Correct denominators and primary results

| Analysis | Unit and result |
|---|---|
| Approval/capacity comparison | 15 matched case pairs, 30 logical cells, 27 distinct inputs |
| Core solver comparison | 810 actual paired seeds, 1,620 actual solver calls, 180 additional reused logical labels |
| Exact approval effect | 8/15 higher HAFI, 2/15 equal HAFI with lower energy, 5/15 ties |
| Deterministic target repair | 20/27 distinct inputs exact |
| Shared initial population | 706/810 actual pairs exact; 165 improve on target repair |
| GA evolution | 93/810 improve HAFI; 84 reach exact, 9 improve but remain suboptimal; 11 initially suboptimal remain unchanged |
| Final GA | 790/810 exact (97.53%); all 20 misses in moderate H03, binding capacity and extended approvals |
| Final matched sampling control | 810/810 exact; 790 paired ties, 20 control wins, 0 GA wins |
| Grid sensitivity | 73/80 exact GA runs on 30-minute grid; 70/80 on 15-minute grid |
| Budget sensitivity | 33 inputs, 990 calls: 900 feasible and exact; 90 shortfall prechecks |

The approval comparison uses exact model references. It establishes attainable differences within the selected cases, not a GA-induced benefit. In the equal-HAFI cases, energy drops by 0.045 and 0.140 kWh/day, equivalent to PHP 16.20 and 50.40 over 30 days at the assumed rate. These are modeled costs rather than measured bill savings.

Moderate H03 illustrates the interaction with shared capacity. Original approvals yield 80.36% HAFI; extended approvals yield 88.75% with an 11-hour laptop cap and 80.71% with a five-hour cap (same projected cost, PHP 1,027.80). The constrained extended plan reduces study from five to three hours and increases cooling from five to eight, preserving essential minima. HAFI is not a measure of fairness or guaranteed service quality.

The paired control uses the same repair, initialization, decoder and proposal count as GA. It is a no-evolution internal control, not a repair ablation, external solver benchmark, or evidence of GA dominance. GA averages 297.0 decoder calls, 1,351.6 repair deletions and 0.232 s; control averages 3,212.8 calls, 16,506.9 deletions and 1.049 s. These differences establish a quality/work trade-off under the recorded setup, not hardware-independent speed. The GA's 20 misses comprise 12 gaps of 0.1786 HAFI percentage points and eight gaps of 0.3571 percentage points. All 20 tie the exact reference in energy.

## Sequential outcomes

Each row uses the 90 started synthetic trajectories for one policy, with mutually exclusive outcome categories.

| Policy | Completed within budget | Completed over budget | Stopped at essential shortfall | Within budget / all starts |
|---|---:|---:|---:|---:|
| Static | 30 | 10 | 50 | 33.33% |
| One update | 60 | 10 | 20 | 66.67% |
| Repeated | 70 | 0 | 20 | 77.78% |

The repeated policy has 100% compliance among its 70 completed cycles, not among all 90 starts. The 20 stopped trajectories cannot be reported as successful savings or full-cycle HAFI. At day 10, the two adaptive policies share 30 recovered rate-shock and 30 recovered expense-shock states (count each state once). At day 20, all ten H01 second-expense cases recover, whereas H02 and H03 have shortfalls of PHP 8.30 and PHP 15.62 respectively. Additional financial resources alone cannot remedy physical unavailability of an essential appliance. The catalog example is illustrative, with one seed per path and policy, not a household trial. Step 6 found conflicting published AC and refrigerator coefficients. Holding the archived allocations and ledger events fixed while using the lower DOE/manufacturer figures changes the expense-path modeled costs from PHP 658.10/658.10/630.20 to PHP 632.00/632.00/604.40. All three fall below the PHP 650 allowance in that arithmetic check; this is not a rerun or a claim of optimized results under the alternatives. See [external validity evidence](EXTERNAL_VALIDITY.md) and [fixed-plan check](CATALOG_RATING_SENSITIVITY.json).

## Evidence map

All links are relative to this document in the integrated repository.

- [Frozen core inputs](../../v3_results/core/manifest.json), [actual scalar runs](../../v3_results/core/actual_runs.csv), [matched runs](../../v3_results/core/paired_runs.csv), [logical runs](../../v3_results/core/logical_runs.csv), [exact references](../../v3_results/core/references.jsonl), and [model comparisons](../../v3_results/core/model_comparison.csv).
- [Core artifact hashes](../../v3_results/core/artifact_manifest.json), [archived independent method check](../../v3_results/core/method_check.json), and [archived allocation verification](../../v3_results/core/verification.json).
- [Sequential design](../../v3_results/sequential/design.json), [ledger records](../../v3_results/sequential/trajectories.jsonl.gz), [summary](../../v3_results/sequential/summary.json), [outage checks](../../v3_results/sequential/outages.json), [catalog trajectories](../../v3_results/sequential/catalog_trajectories.json), and [provenance](../../v3_results/sequential/provenance.json).
- [Interval sensitivity records](../../v3_results/interval_sensitivity/results.jsonl).
- [Budget sensitivity inputs](../../v3_results/budget_sensitivity/cases.json), [runs](../../v3_results/budget_sensitivity/runs.jsonl), [summary](../../v3_results/budget_sensitivity/summary.json), and [provenance](../../v3_results/budget_sensitivity/provenance.json).
- [New read-only verifier](../../tools/verify_v3_results_interpretation.py) and [its deterministic verification output](RESULTS_INTERPRETATION_VERIFICATION.json).

From repository root:

```sh
python -m tools.verify_v3_results_interpretation > /tmp/results-interpretation.json
diff -u docs/v3/RESULTS_INTERPRETATION_VERIFICATION.json /tmp/results-interpretation.json
python -m tools.verify_v3_sequential
```

The new verifier checks 38 core artifact hashes, independently recalculates the 27 stored reference allocation witnesses, checks 1,620 actual scalar records against those references and reconciles reuse and paired outcomes. It checks sequential status categories, ledger/accounting evidence and outages; the existing independent ledger verifier checks all 279 trajectories (270 core, nine catalog) and 20 seed-indexed outage diagnostics (two distinct states). It checks 160 interval GA records against 16 stored references and eight grid pairs, and reconciles all 990 supplementary budget calls including 900 final allocation witnesses and 90 shortfall prechecks. The 310,527 enumerated matrices and 247,914 verified allocations are counts from the earlier core audits, not fresh enumerations or a replay of all core GA search histories in this revision.

## Interpretation limits and defense

- Repeated seeds measure algorithmic variation, not household sampling. There are three synthetic profiles, rather than a representative household sample.
- Do not claim actual bill reductions, empirically calibrated budget factors, equivalent appliance service quality, fairness, universal optimality, superiority over other algorithms, or guaranteed recovery.
- A finer duration interval expands the attainable set; it also changes the search space and the physical duration of each mutation step. The grid study does not isolate either search effect.
- The historical sequential archive identifies its publication commits and artifacts, but its original execution revision and environment are unknown. Do not infer those from publication metadata. Step 7 reran the sequential and interval studies using the byte-matched public research files in a clean local checkout, checked the historical core and budget archives, and stored dated reproduction evidence separately: [reproducibility report](REPRODUCIBILITY.md), [comparison output](../../v3_results/reproduction/2026-12-17/comparison.json). This verifies repeatability, not the original execution environment; leave the historical records intact.
- The principal methodological contribution is the modeled joint effect of approved alternatives, essential protection, resource capacity and budget-aware replanning, supported by a GA implementation and controlled synthetic evidence.
