# KuryenTipid

**An Adaptive Genetic Algorithm-Based Approach to Household Energy Optimization Under Financial Constraints**

CSC171 (Algorithms) | Simulation-based computational research | Computational package with supplementary benchmark, rate sensitivity and Phase 1 gap-validation experiments, December 12, 2026

KuryenTipid allocates daily electricity-dependent activity durations under a household's financial cap. It maximizes the Household Activity Fulfillment Index (HAFI), protects specified essential activity minimums, reports essential-budget shortfalls, and recalculates plans when expenditure or the prospective effective rate changes. It is a research prototype, not a utility billing calculator or a smart-home controller.

## Interface preview — Phase 4.1

The interactive interface preview is in [`web/`](web/). Open `web/index.html` in your browser, with all four web files together, or serve it from this repository:

```bash
python -m http.server 8000 --directory web --bind 127.0.0.1
```

Then open http://localhost:8000. This step uses verified saved research results. Navigation, sample selection, draft editing and the essential-budget check work; live GA execution will be connected in Step 4.2. The Python research engine and archived outputs are unchanged. See [interface scope, screenshots and verification](docs/INTERFACE_PREVIEW.md).

![KuryenTipid interface preview](docs/interface/overview-desktop.jpg)

## Reproduce the study

Python 3.12 or newer is recommended. No external packages are required. From the project root:

```bash
python verify_package.py
python verify_benchmark.py
python verify_rate_sensitivity.py
python run_phase1.py --verify
```

This checks the archived file hashes and independently recomputes the recorded allocations and financial constraints. It does not rerun genetic search. To rerun the simulations, use a **separate working copy** of this repository so the archived results are preserved:

```bash
python run_ga_study_v2.py
python run_repair_ablation.py
python run_benchmark.py
python run_rate_sensitivity.py
python run_phase1.py
python verify_package.py
python verify_benchmark.py
python verify_rate_sensitivity.py
python run_phase1.py --verify
```

The scripts regenerate their output directories. The Version 2 results were originally generated in Python 3.12.3; the ablation and independent package verification were executed in Python 3.13.5. The manifests record input and output hashes, software versions, seeds and GA settings. A new manifest will record the environment of a new execution; its generation timestamp may differ. Exact byte-level reproduction of archived outputs is not guaranteed on all Python versions. `verify_package.py` validates the expected results of this frozen experiment, not arbitrary future datasets.

## Study design and findings

| Experiment | Main result |
|---|---|
| Household pilot | 360/360 feasible GA allocations; 3 intentionally unaffordable scenarios identified before GA |
| Adaptive recovery | 450 midcycle trials; 390 recalculated feasible plans; 300/300 recoverable overruns resolved; 60 essential shortfalls detected |
| GA contribution | Evolution improved the initial best HAFI in 175/360 pilot runs; final HAFI exceeded repair-only HAFI in 4/12 feasible scenarios |
| Repair ablation | 360 paired seeds (720 runs); repair wins 4, ties 356, rejection wins 0; mean final HAFI 77.493% vs 77.483% |
| Supplementary benchmark | GA and simulated annealing each reach the exact lexicographic optimum in 360/360 runs; greedy repair alone matches 8/12 feasible scenarios; SA has lower full-budget runtime in this implementation |
| Rate sensitivity | 450/450 feasible and exact-optimal recalculations; 180/180 projected violations from rate increases resolved; 180/180 rate-decrease trials improved HAFI |
| Proportional rationing | 77.493% vs 73.596% mean HAFI; GA higher in 9/12 scenarios, proportional policy more even in minimum discretionary fulfillment in 9/12 |
| Joint financial shocks | 360 new joint cases (210 feasible GA runs, 150 essential shortfalls), plus 450 reused axis controls; all 30 recoverable violations in new cases resolved |
| Essential minimum sensitivity | 720 shifted cases (600 feasible GA runs, 120 essential shortfalls), plus 180 reused controls; all 780 feasible allocations exact optimal |

The ablation isolates **budget repair during evolution**. Both arms share a repaired starting population and essential/desired bound clipping. The repair arm reproduces the archived Version 2 fitness values. These are not independent additional household observations; repetitions characterize the stochastic solver on the same synthetic scenarios.

## Repository guide

- `run_ga_study_v2.py` — corrected, preserved core GA, pilot diagnostics and adaptive experiment.
- `run_repair_ablation.py` — final paired ablation of budget repair during evolution.
- `run_benchmark.py` — supplementary GA/SA benchmark, greedy baseline and exact enumeration.
- `verify_benchmark.py` — independent exact verification of all benchmark allocations and hashes.
- `benchmark_results/` — detailed runs, exact references, paired comparisons, summary and manifest.
- `docs/BENCHMARK.md` — supplemental experimental method, findings and interpretation.
- `run_rate_sensitivity.py` — prospective midcycle rate changes using archived moderate plans and unchanged v2 GA.
- `verify_rate_sensitivity.py` — independent exact checks of the 450 rate-change trials.
- `rate_results/` — detailed runs, summaries and manifest.
- `docs/RATE_SENSITIVITY.md` — rate-change method, findings and analytical affordability thresholds.
- `run_phase1.py` — proportional rationing, combined shocks, essential minimum sensitivity; `--verify` checks archived results.
- `phase1_results/` — grouped seed-level allocations, summary, manifest.
- `docs/PHASE1_GAP_VALIDATION.md` — design, results, reproducibility and limitations of the final experimental extension.
- `verify_package.py` — independent, exact-arithmetic allocation checks and hash validation.
- `inputs/` — current household profiles and appliance/activity parameters.
- `results/` — Version 2 pilot and midcycle results, diagnostics, validation log and manifest.
- `ablation_results/` — paired ablation runs, summary and manifest.
- `original_pilot/` — unchanged earlier pilot for archival comparison; its legacy household budgets are not used in Version 2.
- `docs/RESEARCH_MODEL.md` — mathematical formulation and scope.
- `docs/FINAL_RESULTS.md` — final methods, results, interpretation and limitations for manuscript preparation.
- `docs/SOURCES_AND_ASSUMPTIONS.md` — verified source anchors and limits of the synthetic dataset.

## Scope and limitations

All three profiles are illustrative low-consumption households, not measured or representative samples. The PHP 12/kWh flat rate and exact appliance average watts, activity durations and fixed energy values are scenario assumptions. The implemented experiment uses one appliance method per activity, independent daily duration bounds, a repeated daily plan, no clock-time scheduling, and no shared-device conflicts. The general formulation allows alternative methods, but substitution has not been tested. HAFI measures duration fulfillment, not comfort or welfare. Exact enumeration confirms global optimality for the 12 tested feasible pilot scenarios only. No claim of general GA superiority or measured real-world savings is made. The ablation shows only a modest difference in these small search spaces. The separate benchmark confirms identical final quality for GA and SA; neither scalability nor robustness to measurement errors is established.

The prospective rate experiment additionally verifies exact optimality in 15 household/allowance pairs; it assumes a uniform updated rate over remaining days, no retroactive charges, and no simultaneous expenditure overrun. The separate Phase 1 factorial extension tests joint shocks and the cooling-minimum sensitivity experiment tests changes in declared essential needs. These do not test actual utility billing or validate household preferences. See the Phase 1 document for the trade-off between mean HAFI and minimum discretionary fulfillment, and distinguish reused controls from newly executed GA runs.
