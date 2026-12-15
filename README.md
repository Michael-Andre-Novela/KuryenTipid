# KuryenTipid

**An Adaptive Genetic Algorithm-Based Approach to Household Energy Optimization Under Financial Constraints**

CSC171 (Algorithms) | Computational study with synthetic households | Research package and local web app

KuryenTipid allocates daily electricity-dependent activity durations within a household budget. It maximizes the Household Activity Fulfillment Index (HAFI), protects declared essential minimums, diagnoses shortfalls, and can recalculate a plan as spending or the future electricity rate changes. Household inputs and catalog ratings in the experiments are synthetic assumptions.

## Current V3 app

Install the requirements and start the local server from the repository root:

```bash
python -m pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:8000**. The V3 interface has Overview, Household Setup, Budget Plan, Adaptive Recovery, Saved Work, and Research Notes. The Overview shows the latest V3 plan saved in the current browser. The older V2 interface is available at **http://127.0.0.1:8000/legacy**.

To reproduce the catalog example, open **Household Setup**, load the six-appliance example, and calculate a plan. Open **Adaptive Recovery**, select the example's day 20 expense shock, and recalculate. The projected cost changes from PHP 593.10 to PHP 630.20 after both expenses. The revised allocation keeps four fan hours and removes AC use. **Saved Work** reopens the browser's saved plans. V3 interface files are in `web/v3/`.

Under **Household Setup → Electricity budget**, choose a **Planning interval** of 30 or 15 minutes. Saved plans record the interval and Adaptive Recovery uses it when recalculating. See the [time interval sensitivity experiment](docs/v3/INTERVAL_SENSITIVITY.md) for the paired comparison.

## Research status

The V3 computational study is complete through its core household experiment and sequential financial experiment. The final research task is to synthesize the published evidence into the manuscript and presentation. No additional simulation is required to complete the archived study.

| Study stage | Status and results |
|---|---|
| V3 input validation and exact appliance decoder | Complete. The [Step 1 audit](docs/v3/STEP1_AUDIT.md) documents the exact decoder and essential-feasibility checks. |
| GA, repair, and contribution checks | Complete. The [Step 2 audit](docs/v3/STEP2_AUDIT.md) records implementation checks and one illustrative paired run. |
| Core household experiment | Complete. All 1,620 executions produced feasible plans. GA reached the exact objective in 790 of 810 runs. The matched no-evolution control reached it in all 810. See [Step 3 results](docs/v3/STEP3_RESULTS.md), [summary](v3_results/core/overview.json), and [verification](v3_results/core/verification.json). |
| Sequential financial experiment | Complete. The verifier passed on all 279 trajectories. In completed core cycles, repeated replanning avoided budget breaches, while static and one-update policies each had 10 breaches. See [Step 4 results](docs/v3/STEP4_RESULTS.md) and [machine-readable summary](v3_results/sequential/summary.json). |
| V3 interface | Implemented. The app provides household setup, appliance choices, adaptive recovery, saved plans, and a concise dashboard. The interface demonstrates the model and does not change the research results. |

The results describe the stated synthetic scenarios and solver settings. They do not establish general GA superiority, population-wide effects, measured household savings, or actual utility-bill outcomes. The next research extension, if required, would need suitable measured household inputs and a separately defined study protocol.

## Research documents

| Document | Contents |
|---|---|
| [V3 scope](docs/v3/SCOPE.md) | Research question, objectives, and boundaries |
| [Literature and gap register](docs/v3/LITERATURE_AND_GAP.md) | Reviewed studies and carefully stated research gap |
| [Mathematical model](docs/v3/MODEL.md) | Objectives, constraints, derivations, and assumptions |
| [Algorithm](docs/v3/ALGORITHM.md) | GA representation, decoder, repair, and processing steps |
| [Experimental protocol](docs/v3/EXPERIMENTAL_PROTOCOL.md) | Matched model and repeated financial experiments |
| [Final results](docs/FINAL_RESULTS.md) | Earlier study results and limitations |
| [Phase 1 gap validation](docs/PHASE1_GAP_VALIDATION.md) | Supplementary V2-era sensitivity experiments |

Use the [Step 3 verification instructions](docs/v3/STEP3_RESULTS.md#verify-the-published-records) to audit the core results and exact references. Run `python -m tools.verify_v3_sequential` to check the published Step 4 gzip archive, and `python -m tools.report_v3_sequential` to reproduce its case and checkpoint tables. The broader archived-package checks are listed below.

## Run the archived V2 interface — Phase 4.3

The interface runs the preserved Python GA for submitted household inputs, compares a previous plan with a recalculation after spending or the prospective rate changes, and keeps household settings and calculation history in a local SQLite database.

From the repository root, with Python 3.12 or newer:

```bash
python -m pip install -r requirements.txt
python app.py
```

Open **http://localhost:8000/legacy** and keep the terminal running. In **Household setup**, review the sample assumptions, edit the inputs, and optionally name and save the household. Select **Generate GA plan** to calculate and record a new result. For a feasible plan, **Adaptive recovery** accepts already-incurred expense, days remaining, and a future effective rate. **Saved work** reopens household settings and calculation history after a refresh or restart. **Download audit JSON** exports the original inputs, allocation or shortfall, checks, engine fingerprint, run settings, and saved-record metadata.

Research examples, current calculations, and stored records are clearly identified. Household updates are version-checked; changing current settings does not rewrite an earlier calculation. Editing inputs clears the current result view, while recorded results remain available in **Saved work**. Unsaved form edits are still temporary. Research notes always describe the archived experiments.

The default database is `instance/kuryentipid.sqlite3`; `.gitignore` excludes local database files from normal commits. See [local setup and calculation API](docs/LIVE_APP.md), [saved-work setup and persistence API](docs/SAVED_WORK.md), and [the Phase 4.3 audit record](docs/PHASE4_3_AUDIT.md). The [Phase 4.2 audit](docs/PHASE4_2_AUDIT.md) remains the historical integration record. The app is a local demonstration; publishing repository code does not deploy a Python server.

![KuryenTipid saved households and calculation history](docs/interface/saved-work.jpg)

Opening `web/index.html` directly still provides saved examples, with live calculations unavailable. Keep the web files together. The [Phase 4.1 interface record](docs/INTERFACE_PREVIEW.md) documents the earlier static preview.

## Reproduce the study

Python 3.12 or newer is recommended. The research scripts require no external packages; Flask is needed only for the live application above. From the project root:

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

- `kuryentipid_v3/` — separate versioned inputs, exact decoder, verifier, GA, repair, matched random control and audit CLIs.
- `experiments/v3/`, `inputs/v3/`, `v3_results/core/` — frozen scenarios, experiment runner, summaries and evidence for Step 3.
- `examples/v3/` — explicitly synthetic shared-device and shared-laptop diagnostic inputs.
- `docs/v3/INPUT_AND_DECODER.md`, `docs/v3/STEP1_AUDIT.md` — implemented input/decoder usage and correctness/preservation audit.
- `docs/v3/GA_AND_REPAIR.md`, `docs/v3/STEP2_AUDIT.md`, `docs/v3/STEP2_SMOKE.json` — GA/repair usage, correctness audit and one paired implementation check.
- `app.py`, `kuryentipid/planner.py`, and `requirements.txt` — local API, validated adapter, and pinned Flask dependency.
- `kuryentipid/storage.py` — local SQLite household settings and immutable calculation snapshots.
- `web/` — interface with research examples, live GA calculations, and Saved work.
- `tests/` — planner/API/storage regression checks, browser-client transport tests, and separate V3 input/flow/decoder/repair/search/reference/CLI checks.
- `docs/LIVE_APP.md` — local setup, calculation API, and audit fields.
- `docs/SAVED_WORK.md` — database setup, saved-household workflow, and persistence API.
- `docs/PHASE4_3_AUDIT.md` — persistence integration verification and focused commit history.
- `docs/PHASE4_2_AUDIT.md` — historical live-GA integration audit.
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

This paragraph summarizes the archived V2 experiments. Their three household profiles, PHP 12/kWh rate, appliance power, activity durations, and fixed energy values are synthetic assumptions. V2 used one appliance method per activity and did not model clock-time scheduling or shared-device conflicts. The completed V3 study separately tested approved appliance alternatives and shared device-hour limits under its own synthetic scenarios. HAFI measures duration fulfillment, not comfort or welfare. Exact enumeration confirms global optimality for the 12 tested feasible pilot scenarios only. No claim of general GA superiority or measured real-world savings is made. The ablation shows only a modest difference in these small search spaces. The separate benchmark confirms identical final quality for GA and SA; neither scalability nor robustness to measurement errors is established.

The prospective rate experiment additionally verifies exact optimality in 15 household/allowance pairs; it assumes a uniform updated rate over remaining days, no retroactive charges, and no simultaneous expenditure overrun. The separate Phase 1 factorial extension tests joint shocks and the cooling-minimum sensitivity experiment tests changes in declared essential needs. These do not test actual utility billing or validate household preferences. See the Phase 1 document for the trade-off between mean HAFI and minimum discretionary fulfillment, and distinguish reused controls from newly executed GA runs.
