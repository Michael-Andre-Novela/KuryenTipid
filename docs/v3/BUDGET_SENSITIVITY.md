# Budget sensitivity results (supplementary, 2026-12-17)

See the frozen BUDGET_SENSITIVITY_PROTOCOL.md. This experiment does not replace the core evidence or establish empirical budget classifications.

## Verification

- 33 cases, 990 attempted planner calls (30 seeds per case).
- 90 calls (three alpha = -0.10 cases) returned ESSENTIAL_SHORTFALL without evolution; 900 feasible GA runs completed all 4,800 proposals and matched both exact HAFI and energy.
- Exact references directly enumerated 42,840 approved method matrices before shared capacity filters, once per profile across budget levels. All 9 coincident core reference objectives agreed; exact HAFI was nondecreasing at sampled factors.
- All 900 allocations were independently recalculated for constraints, energy, cost, HAFI, and objective agreement; standalone archive verification returned PASS.
- Lowest sampled factor reaching full HAFI: H01 1.00, H02 1.00, H03 0.85. These are sampled levels, not exact breakpoint estimates.
- At alpha 0, HAFI exactly equaled the essential floor in each profile. At alpha -0.10, minimum essential cost shortfalls were PHP 15.41, 24.05, 32.76.
- The supplementary configurations deliberately use loose capacity; the 20 core GA misses in the binding H03 configuration remain valid. No claim of universal optimality or superiority, and no inference that the original factors are empirically representative. Six workers were used; runtimes are not a controlled performance benchmark.

## Reproduction

From repository root (Python 3.12+, matplotlib for plotting):

    python -m experiments.v3.run_budget_sensitivity --output ../budget-sweep-rerun --workers 6
    python -m experiments.v3.run_budget_sensitivity --output v3_results/budget_sensitivity --verify
    python -m experiments.v3.plot_budget_sensitivity --summary v3_results/budget_sensitivity/summary.json --output docs/v3/latex/figures/ktfig_budget.png

The raw inputs, exact reference summaries, seed-level final allocations, environment/settings and source hashes are in v3_results/budget_sensitivity. Results can be reproduced deterministically except elapsed seconds. The source hashes correspond to unchanged research code at local 66d7090b61677ca91db87ef38d3b72f22b872a44, verified in the prior audit against remote main f28b0ef2bc3c045f109e47730dbcaeaf22ec2625. The first execution attempt was rejected by the scenario-ID validator before any calls due to a decimal point in the ID; the corrected identifiers did not alter factors or inputs. The successful archive alone is included.
