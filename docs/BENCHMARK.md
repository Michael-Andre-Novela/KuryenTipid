# Supplementary comparative benchmark (December 11, 2026)

This follow-up experiment extends the frozen GA-only Version 2 study. The original study, inputs, algorithms, and recorded outputs are preserved. GA remains the proposed method. This is a controlled comparison on the existing small synthetic instances, not a claim of general GA superiority or a preregistered experiment.

## Experimental design

- 15 existing pilot scenarios: 12 feasible and 3 essential shortfalls. The legacy adaptive-midcycle pilot instances use back-derived incurred expenses; actual continue-versus-recalculate trials are documented separately in the Version 2 study.
- Both stochastic methods use the same discrete half-hour representation, budget, essential bounds, lexicographic HAFI/energy objective, and greedy repair. The GA parameters and random call order reproduce Version 2. The two methods share 50 repaired initial draws (first replaced with the essential seed). SA starts at the best initial candidate; GA retains the population.
- 30 independent random seeds per feasible scenario (0--29; SA search stream seed+20000). The GA and SA each have 4,800 post-initialization proposal attempts (duplicates count); both use cached fitness values. A proposal attempt is not a count of all internal energy or objective computations. SA changes one random activity by +/-1 or +/-2 half-hour units and applies the same repair. It accepts lexicographically improving moves, and may accept worse ones according to exp(delta/T). The temperature decreases geometrically over 4,800 proposals. Initial/final temperatures correspond to 0.8/0.01 acceptance of a median one-half-hour HAFI loss, selected before the run rather than tuned to its outcomes.
- SA's acceptance score is V minus epsilon times normalized energy above the minimum. With n activities and integer half-hour desired targets t_i, epsilon = 1/(2*n*lcm(t_i)). The energy term is smaller than the minimum positive HAFI lattice step, so the scalar preserves the lexicographic order on these finite instances. Final selection and reporting use the original lexicographic objective.
- Exact enumeration independently examines every bounded integer allocation using rational arithmetic, rejects unaffordable allocations, and selects the lexicographically greatest (HAFI, -energy) tuple. The greedy baseline applies the existing repair directly to the desired-duration allocation. No stochastic search is performed for the three infeasible cases.
- Search runtime is descriptive wall-clock time from one local Python environment; it excludes shared initialization and exact enumeration. Execution order alternates by seed. Both methods execute their full budgets, not early termination at the known optimum. Reference optima are used for logging, not as search guidance. The exact reference and greedy method are not evaluated in a matched runtime contest.

## Results

| Metric | GA | SA |
|---|---:|---:|
| Stochastic runs | 360 | 360 |
| Budget- and essential-feasible | 360 | 360 |
| Exact lexicographic optimum | 360 | 360 |
| Mean final HAFI | 77.4929728836% | 77.4929728836% |
| Mean post-init proposals to first exact optimum | 69.5194 | 79.8167 |
| Median post-init proposals (all runs) | 0 | 0 |
| Median post-init proposals (not initially optimal) | 58 | 75 |
| Maximum proposals to first optimum | 1747 | 1665 |
| Median full search runtime (ms) | 30.1300 | 14.4525 |

All 360 final paired fitness tuples tie. GA attains the reference earlier in 96 pairs; SA in 78; ties in 186 (185 start at the optimum). SA has lower full-budget runtime on this environment; GA requires fewer proposals on average. Both match the same exact optimum on every feasible case. There are 315, 2,835, and 6,237 bounded allocations for H01, H02, and H03 respectively. Exact enumeration confirms the three essential-shortfall scenarios have zero feasible allocations. Greedy repair attains the exact optimum in 8/12 cases, leaving a gap in four. Multiple distinct optimal allocations may share the same objective tuple (e.g., H02 moderate).

## Interpretation and limitations

GA is demonstrably effective on these modeled small problems, but SA is equally effective in final quality and faster at the full fixed proposal budget in this implementation. The common strong repair and small search spaces explain the substantial initial optimality. The comparison isolates different search strategies under shared constraint handling; it does not compare independently tuned best implementations or establish that the GA is indispensable. No statistical significance claim or generalization from 30 seeds to independent household populations is made. The instances are synthetic, and the study does not verify tariff realism, real electricity savings, satisfaction, multiple appliance methods, scalability, or robustness to input measurement errors. More algorithms on the same tiny search spaces are unlikely to resolve these limitations. Future evaluation should prioritize independent larger instances and input sensitivity, and measured household data if available. For the current paper, report the benchmark as a supplementary comparison and do not claim broad performance superiority. The original Version 2 adaptive results and repair-ablation results remain unchanged.

## Reproduction

`python verify_package.py` checks the original archived experiments. `python verify_benchmark.py` independently enumerates all 15 scenarios from the raw CSVs, recomputes the 720 final exact allocations, checks paired outcomes, checkpoints, summaries, and file hashes. `python run_benchmark.py` regenerates the supplemental output in a separate working copy; recorded wall-clock timings vary by environment. All scripts require only the Python standard library. The manifest records parameters and hashes.

## Methodological references

- Kirkpatrick, S., Gelatt, C. D., Jr., & Vecchi, M. P. (1983). Optimization by simulated annealing. *Science, 220*(4598), 671--680. https://doi.org/10.1126/science.220.4598.671
- Beiranvand, V., Hare, W., & Lucet, Y. (2017). Best practices for comparing optimization algorithms. *Optimization and Engineering, 18*, 815--848. https://doi.org/10.1007/s11081-017-9366-1
