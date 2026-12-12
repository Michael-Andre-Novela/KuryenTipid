# KuryenTipid

**An Adaptive Genetic Algorithm-Based Approach to Household Energy Optimization Under Financial Constraints**

CSC171 (Algorithms) | Simulation-based computational research | Computational package with supplementary benchmark, rate sensitivity and Phase 1 gap-validation experiments, December 12, 2026

KuryenTipid allocates daily electricity-dependent activity durations under a household's financial cap. It maximizes the Household Activity Fulfillment Index (HAFI), protects specified essential activity minimums, reports essential-budget shortfalls, and recalculates plans when expenditure or the prospective effective rate changes. It is a research prototype, not a utility billing calculator or a smart-home controller.

## V3 appliance planner

Start the local web application with `python app.py` after installing `requirements.txt`. Open `http://127.0.0.1:8000` for the V3 dashboard and select **Household setup** to calculate a plan. The dashboard shows the latest plan saved in the current browser. Edit appliances, daily activity needs and approved appliance choices. Each choice refers to one activity ID and one appliance ID.

To reproduce the [Step 4 catalog demonstration](docs/v3/STEP4_RESULTS.md#six-appliance-example), calculate the loaded six-appliance example, then open **Adaptive recovery**, select **Enter the example’s day 20 expense shock**, and recalculate. The first plan uses four fan hours and half an AC hour at a projected PHP 593.10. The revised plan keeps four fan hours and removes AC use at a projected PHP 630.20 after both expenses. **Saved work** lets you reopen inputs and results saved in the current browser. The V3 interface lives in `web/v3/`.

## V3 step 3 completed — core household experiments

[Read the household results and GA analysis](docs/v3/STEP3_RESULTS.md) · [Summary tables](v3_results/core/overview.json) · [Verification](v3_results/core/verification.json)

All **1,620 executions** produced feasible plans. The GA improved on its initial population in 93 of 810 runs and reached the exact objective in **790 of 810**. The paired no-evolution control reached it in all 810. The GA used fewer decoder calls and less time on average. The extended appliance model raised attainable HAFI in eight of 15 cases and reduced energy at equal HAFI in two more.

All 27 scenario archives and their [file hashes](v3_results/core/artifact_manifest.json) are included. See the [verification instructions](docs/v3/STEP3_RESULTS.md#verify-the-published-records) for a fresh run or for checking the original records. Sequential financial experiments and the V3 appliance planner are now documented below and in the linked experiment records.

## V3 step 2 completed — GA, repair and contribution records

The separate V3 engine now runs the prescribed GA over activity durations, with exact appliance decoding, terminating repair, and full contribution/work logs. A matched random-search control uses the same initialization, decoder, repair and 4,800-proposal budget. Both commands below print complete audit JSON; they need only Python's standard library:

```bash
python -m kuryentipid_v3.search_cli examples/v3/shared_laptop.json --seed 0 --arm ga > ga_seed0.json
python -m kuryentipid_v3.search_cli examples/v3/shared_laptop.json --seed 0 --arm random > random_seed0.json
```

The Step 2 audit recorded **152 passing V3 tests**. In the single paired shared-laptop implementation check, both arms improve initial HAFI from 82.8125% to 84.375%, with a projected PHP 730.80 expense against the supplied PHP 732.38 budget. GA first reaches that fitness at generation 13; the control reaches it at generation 71. This is one seed on a synthetic example, not the declared research matrix or evidence of general superiority. The final allocation uses the laptop for four study hours and two entertainment hours, plus one entertainment hour on the television.

See the [GA/repair guide](docs/v3/GA_AND_REPAIR.md), [step 2 audit](docs/v3/STEP2_AUDIT.md), and [machine-readable paired check](docs/v3/STEP2_SMOKE.json). The live application below continues to use V2.

## V3 step 1 completed — exact inputs and appliance decoding

The separate `kuryentipid_v3` package validates versioned household inputs, assigns specified activity durations to approved appliances at minimum energy, and checks essential physical feasibility and financial shortfall. Shared appliances have one combined capacity; results retain exact rational values and independently checked flow/allocation witnesses. The GA builds on this component as described above.

Try the synthetic shared-laptop essential check from the repository root; this command needs only Python's standard library:

```bash
python -m kuryentipid_v3 examples/v3/shared_laptop.json
```

For a particular set of activity totals, expressed in **half-hours**:

```bash
python -m kuryentipid_v3 examples/v3/shared_laptop.json --totals cooling=8 lighting=10 study=8 entertainment=4
```

This checks and decodes the requested durations; it does not search for the best durations. The JSON identifies physical feasibility separately from affordability and includes normalized inputs, exact results, scenario/source hashes and a rounded display summary. See the [input schema and decoder guide](docs/v3/INPUT_AND_DECODER.md) and [step 1 audit](docs/v3/STEP1_AUDIT.md). The 91 Step 1 tests include independent direct-method enumeration; they are correctness checks, not GA performance experiments.

## Phase 4.4 completed — Version 3 design

The V3 design extends the research to approved appliance alternatives and shared appliance capacities. It specifies a GA that selects activity durations, an exact flow decoder that assigns those durations to appliances, and separate physical-feasibility and essential-budget diagnostics. The input/decoder and GA/repair portions are now implemented and checked as described above. The live application below still implements Phase 4.3 with the preserved V2 model.

| Document | Purpose |
|---|---|
| [Scope and feature decisions](docs/v3/SCOPE.md) | Research question, four objectives, core features and implementation boundaries |
| [Literature and gap register](docs/v3/LITERATURE_AND_GAP.md) | Ten selected studies, inspected evidence, careful comparisons and unresolved access |
| [Mathematical model](docs/v3/MODEL.md) | Definitions, equations, derivations, exact essential feasibility and representation proof |
| [Algorithm and data transformations](docs/v3/ALGORITHM.md) | GA encoding, decoder, terminating repair, settings and auditable processing steps |
| [Experimental protocol](docs/v3/EXPERIMENTAL_PROTOCOL.md) | Matched model comparisons, evolution attribution and repeated financial updates |
| [Phase 4.4 audit](docs/v3/PHASE4_4_AUDIT.md) | Reviews, design checks, preservation record and focused commit history |

The core study separates the effect of new appliance choices from search performance under a shared decoder and repair rule. Remaining-budget planning already has literature precedent; the design makes no first-of-its-kind or general GA-superiority claim. The next research step is the sequential financial experiment.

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

All three profiles are illustrative low-consumption households, not measured or representative samples. The PHP 12/kWh flat rate and exact appliance average watts, activity durations and fixed energy values are scenario assumptions. The implemented experiment uses one appliance method per activity, independent daily duration bounds, a repeated daily plan, no clock-time scheduling, and no shared-device conflicts. The general formulation allows alternative methods, but substitution has not been tested. HAFI measures duration fulfillment, not comfort or welfare. Exact enumeration confirms global optimality for the 12 tested feasible pilot scenarios only. No claim of general GA superiority or measured real-world savings is made. The ablation shows only a modest difference in these small search spaces. The separate benchmark confirms identical final quality for GA and SA; neither scalability nor robustness to measurement errors is established.

The prospective rate experiment additionally verifies exact optimality in 15 household/allowance pairs; it assumes a uniform updated rate over remaining days, no retroactive charges, and no simultaneous expenditure overrun. The separate Phase 1 factorial extension tests joint shocks and the cooling-minimum sensitivity experiment tests changes in declared essential needs. These do not test actual utility billing or validate household preferences. See the Phase 1 document for the trade-off between mean HAFI and minimum discretionary fulfillment, and distinguish reused controls from newly executed GA runs.
