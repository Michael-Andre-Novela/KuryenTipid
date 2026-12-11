# Phase 4.1 — Interface preview record

**Historical record:** the following describes Phase 4.1 at commit `3caa72cbd14a601335c5d8610ec76d39309e71a4`. The current application includes [Phase 4.2 live calculations](LIVE_APP.md); its setup instructions supersede this record.

**Status at Phase 4.1:** interface design and interactive saved-result preview complete. This step does not connect a live optimizer. The original Python GA, its settings, and the archived experiments are unchanged.

## Open the preview

Open `web/index.html` in a current desktop browser. Keep the four Phase 4.1 files in `web/` together. The current checkout has a fifth file, `api.js`, which must also stay with them. No npm packages, Python server, API key, account, or installation is needed for this step. All visual assets and sample data are local; the page makes no external requests unless you follow a research-source link.

Alternatively, from the repository root:

```bash
python -m http.server 8000 --directory web --bind 127.0.0.1
```

Then open http://localhost:8000. Stop the server with Ctrl+C. This command only serves the preview; it does not run the GA. A GitHub source-file link displays source code, not the running interface. This step does not configure public application hosting.

## What you can review

| Screen | Working behavior in this step |
|---|---|
| Overview | Switch Basic, Student, and Family synthetic profiles; see a saved moderate-budget plan, HAFI, required-hour status, activity bars, and cost breakdown. |
| Household setup | Edit budget, effective rate, billing days, fixed load, and activities; add or remove activity rows; validate the essential-budget condition; reset to a sample. |
| Budget plan | Choose full-desired, moderate, tight, or unaffordable archived scenarios; inspect allocated/minimum/desired durations and recorded initial, repair-only, and final HAFI. |
| Adaptive recovery | Select archived past-spending overruns of 0%, 10%, or 20% and prospective rate changes of −20%, 0%, or +20%; compare continuing with recalculating, including essential shortfalls. |
| Research notes | Read concise model explanations and follow links to the existing methods, results, and assumptions. This is not the later analytics dashboard. |

The visual direction uses an emerald navigation sidebar, a light workspace, and activity-level charts. The narrow-screen layout moves navigation above the page and stacks panels. Tables scroll inside their own containers where necessary. Charts also expose their quantities as text.

![Desktop overview](interface/overview-desktop.jpg)

## Research integrity and state handling

- A persistent notice identifies the view as an interface preview using saved results. Scenario selection retrieves a fixture; it does not execute GA.
- All displayed household and appliance values remain synthetic scenario assumptions. HAFI means **Household Activity Fulfillment Index**, the equal-weight mean of allocated/desired activity durations. It is not measured satisfaction or savings.
- The essentials-only HAFI floor is visible beside results. The optional normalized progress is explained as a rescaling, not a new objective.
- Fixed energy appears separately and contributes to cost once; it does not contribute to HAFI.
- Editing any household input hides saved result screens until the user resets. The draft exists in memory only. Selecting another profile or reloading discards it.
- “View inputs” loads the selected saved plan's budget into the draft. The setup page identifies which scenario it starts from. Reset returns to the moderate sample.
- The form checks finite values, positive rate, positive whole days, nonnegative fixed energy and budget, positive watts, duration bounds, and half-hour minimum/desired increments. Its essential-budget calculation is a preview of the feasibility precheck, not a substitute optimization algorithm.
- An unaffordable case shows the essential-cost shortfall and no generated plan. It never silently reduces required hours.
- The adaptive display keeps incurred spending fixed when the prospective rate changes. Both alternatives include the same incurred spending. Currency is rounded for display; saved values retain sufficient precision for comparisons.
- Equal-cost cases say the cost is unchanged. Different allocations with the same HAFI and energy are identified as equivalent; the Student control case demonstrates this.
- GA diagnostics use actual archived values. There is no invented convergence curve or live-search animation.

## Data provenance

`tools/build_preview_data.py` generates `web/demo-data.js` from six source files pinned to research commit `e44024d5db6af9235cdf96141018e043a5e3edb7`:

- `inputs/households.csv` and `inputs/activity_methods.csv`;
- `results/scenarios.csv` and `results/ga_independent_runs.csv`;
- `phase1_results/allocations.jsonl` and `phase1_results/summary.csv`.

The fixture selects original seed 0. It includes **9 feasible pilot plans and 3 pilot shortfalls**, plus **20 feasible adaptive examples and 7 adaptive shortfalls**. The adaptive examples use the already-archived joint-shock matrix, including its reused controls; they are not additional experimental runs.

The generator checks source Git blob hashes, records SHA-256 hashes, and recomputes bounds, half-hour allocations, energy, HAFI, projected expense, and shortfalls with rational arithmetic. It checks computed quantities against archived records. Initial-population and repair-only diagnostics retain their archived six-decimal reporting precision. The fixture check does not rerun GA or redo the study's exact-optimality verification.

```bash
python tools/build_preview_data.py --check
node --check web/app.js
node --check web/demo-data.js
```

To regenerate after a deliberate, reviewed fixture change, run `python tools/build_preview_data.py`. Changed source bytes fail the pinned provenance check until the generator's provenance is explicitly updated.

## Verification completed for this step

- Fixture generation and byte comparison passed for all 39 saved cases, with all six input hashes matching.
- JavaScript syntax checks passed.
- Browser checks confirmed all three profile switches, saved tight-budget and shortfall views, correct scenario inputs, a valid essential-cost calculation, rejection of a zero rate and an off-grid minimum, hiding stale results after edits, and reset behavior.
- The adaptive check confirmed a rate increase leaves incurred cost unchanged and shows the Family joint-shock shortfall. The Student unchanged-condition example correctly shows equivalent allocations and no cost reduction.
- Keyboard skip navigation preserved the current page. Charts and fields expose text labels.
- Desktop and a 390-pixel-wide embedded mobile viewport were visually inspected. The mobile overview and household form had no page-wide horizontal overflow; wide form tables scroll inside their container. This is a responsive-layout check, not testing on a physical phone or a full accessibility certification.
- No application-origin browser errors were observed during these checks.

## Files and the next boundary

`web/index.html` provides the page shell and local SVG icons; `web/styles.css` provides responsive styling; `web/app.js` controls navigation, temporary drafts, validation, and saved-result selection; `web/demo-data.js` is the generated fixture.

This preview is deliberately buildless so the interface can be reviewed immediately. **Step 4.2** will connect a Python API to the preserved `run_ga_study_v2.py` engine, validate incoming configurations on the server, and return actual computed plans and shortfall states. Household persistence, a full research dashboard, and hosting remain later work. That was the Phase 4.1 review boundary. Phase 4.2 is now documented separately.
