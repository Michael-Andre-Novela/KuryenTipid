# V3 step 2 — genetic search, repair and contribution records

The `kuryentipid_v3` package now runs the GA specified in the [Phase 4.4 algorithm](ALGORITHM.md). It searches activity-duration totals and uses the independently checked decoder for appliance assignment. A matched no-evolution control uses the same initialization, decoder, repair and proposal budget. The [step 2 audit](STEP2_AUDIT.md) records tests and a bounded example run.

This guide documents the search implementation step; interval-aware methodology clarifications were added 17 December 2026. The declared household experiment matrix and repeated financial-update experiment are now documented in [core results](STEP3_RESULTS.md) and [sequential results](STEP4_RESULTS.md). The existing V2 app and archived study remain separately identifiable. The earlier [input/decoder guide](INPUT_AND_DECODER.md) remains the schema and diagnostic-command reference.

## 1. Run a GA plan

From the repository root, using Python 3.12 or newer:

```bash
python -m kuryentipid_v3.search_cli examples/v3/shared_laptop.json --seed 0 --arm ga > ga_seed0.json
```

The command writes a complete audit JSON to stdout; the redirection saves it in the named file. Full proposal and repair traces make the output substantially larger than a display summary. The command needs only the Python standard library and does not write the app database or archived result directories.

Run the paired control separately:

```bash
python -m kuryentipid_v3.search_cli examples/v3/shared_laptop.json --seed 0 --arm random > random_seed0.json
```

The same scenario and seed give identical initial populations. Each command starts a separate cold decoder cache. `random` means independent bounded proposals with best-so-far retention; it has no parent selection, crossover or parent-based mutation. It is the planned control for the evolutionary operators, not an additional household optimizer proposed for the application.

To keep using the earlier essential-only diagnostic, run:

```bash
python -m kuryentipid_v3 examples/v3/shared_laptop.json
```

The new CLI defaults to the primary settings; it exposes no hidden early stopping or reduced-effort switch. Exit code 0 means a valid plan or household diagnostic, 2 means invalid input, and 3 means computation failure. A genuine shortfall is a valid diagnostic, not a software crash.

## 2. What happens to the input

| Stage | Transformation | Retained evidence |
|---|---|---|
| Input validation | Raw JSON becomes immutable, sorted records with integer interval counts and exact rational quantities. | Original input text and hash, normalized input and scenario hash |
| Essential precheck | Decode the minimum-duration vector and calculate its projected cost. | Essential assignment, floor, capacity certificate or exact shortfall |
| Initialization | Evaluate essentials using the cold run cache, repair the desired vector, then repair 48 independently sampled vectors. | All 50 initial candidates, raw/clipped/repaired totals and repair steps |
| GA proposals | Select two parents, cross activity genes, mutate, then clip/decode/repair. | Parent vectors and every proposal's transformations |
| Retention | Keep the two best candidates and 48 new candidates for each generation. | Generation-best candidate, objective and work counters |
| Final verification | Recompute service, approvals, device use, energy and expense from the selected method allocation. | Verified final plan or explicit computation failure |

The input model supports 15- and 30-minute intervals; the primary core and sequential experiments use 30 minutes. Mutation steps remain fixed in interval counts. The input model and exact accounting remain as derived in [MODEL.md](MODEL.md). Fixed and committed energy is charged once; it earns no HAFI. The GA changes duration totals, while the decoder finds the minimum-energy approved assignment for those totals. Conditional decoder optimality does not certify globally optimal duration totals.

## 3. Primary settings and repeatability

| Setting | Implemented value |
|---|---|
| Population | 50: essential seed, repaired target and 48 repaired random candidates |
| Generations | 100 |
| Elites | 2 |
| Parent selection | Tournament of 3, with replacement |
| Crossover | Uniform, each parent selected with probability 1/2 for each gene |
| Mutation | Independent probability 9/50 per gene; uniformly chosen step from -2, -1, +1, +2 interval units |
| New proposals | 48 per generation; 4,800 after initialization |
| Fitness | Exact lexicographic pair `(HAFI, -daily_energy)` |
| Cache | Run-local least-recently-used cache, at most 10,000 results |

Fitness ties keep the first drawn tournament winner. Retained candidates use a deterministic ordering by objective, duration vector and method allocation. This ordering supplies reproducibility and does not add a preference objective.

Initialization and post-initialization search use separate local `random.Random` instances. Integer stream seeds come from SHA-256 of `kuryentipid.v3.rng/1|<master seed>|<role>`, where the roles are `initialization`, `ga` and `random`. All derived seeds are recorded. The primary research seeds remain 0–29; the API and CLI accept unsigned 64-bit master seeds.

The 50 initial evaluations are counted separately from 4,800 post-initial proposals. The fixed proposal budget continues after the final fitness is first reached. The explicit boundary exceptions are completed cycles, baseline-only cases, physical/financial essential failure, and no discretionary duration. When every minimum equals its target, the affordable certified essential plan is returned without population creation. Software failure stops the run visibly.

## 4. Repair and its limitations

Repair first clips integer proposals to their essential/desired bounds. It then removes one optional interval at a time:

- **Physical failure:** use activities identified by the decoder's capacity cut, removing the smallest HAFI loss with stable ID tie-breaking.
- **Budget failure:** among optional activities with positive allocated energy, minimize exact HAFI loss divided by guaranteed direct energy saving.
- **Zero-saving case:** remove the smallest-loss optional duration. Releasing shared capacity can enable a cheaper reassignment elsewhere even when the deleted activity itself used zero energy.

For activity `i`, deleting one interval loses `g_i = 1/(n*t_i)` HAFI. The budget rule uses the largest per-interval energy `P_ij Delta/1000` of a positively allocated method for that activity as `q_i`, with zero when none is positive. It is a guaranteed direct saving, not a claim to know the exact marginal saving after reassignment. The [algorithm specification](ALGORITHM.md#4-repair-procedure-and-termination) gives the derivation and termination argument.

Every deletion reduces optional demand by one, so the number of decoder requests per repair is at most the initial clipped optional-count sum plus one. Repair can legitimately reach the essential vector; an emergency replacement after an error is never silently treated as success. It restores feasibility but can bias the search and need not find the highest-HAFI plan. Each deletion is retained with its reason, activity, before/after count, HAFI loss and guaranteed saving when applicable.

## 5. Reading the audit JSON

The envelope is versioned `kuryentipid.v3.search/1`. `summary` contains rounded display values and activity/appliance hours. The exact `result` uses rational numerator/denominator pairs and remains authoritative.

| Field | Interpretation |
|---|---|
| `repaired_target` | Deterministic repair-only baseline from all desired durations |
| `initial_population`, `initial_records` | All initial candidates, with original proposals and repairs |
| `initial_best`, `final_best` | Exact before-search and after-search objective/allocation |
| `generations` | Generation 0 initialization and each later generation's retained best |
| `proposals` | Every post-initialization proposal, including parents, clipping and repair |
| `attribution.hafi_gain_from_initial` | Final HAFI minus initial-best HAFI |
| `attribution.energy_saving_at_equal_initial_hafi` | Energy reduction only when initial and final HAFI are exactly equal; otherwise null |
| `attribution.first_final_best_generation` | First generation attaining the final exact fitness pair, including 0 |
| `work.initial`, `work.search` | Separate initialization and post-initialization counts |
| `work.cache` | Requests, hits, actual decoder invocations, evictions, distinct requested vectors, augmentations and failures |
| `validated` | Whether a returned final search plan passed the independent final arithmetic check |
| `skipped_reason` | Why population search was unnecessary or could not begin |

Raw, clipped, repaired and decoder-request vectors have separate distinct counts. A physically infeasible proposal has no pre-repair financial verdict, represented by null. The budget-proposal count concerns physically decoded proposals already over budget at their first evaluation; physical repair can subsequently expose budget deletions, which are also logged.

Precheck decoding is counted separately from cache misses. Total actual decoder invocations are `precheck_decoder_calls + cache.misses`. Cache hits do not add solver augmentations. Proposal-count equality does not mean equal decoder work or runtime. The cache retains physically infeasible and over-budget decoded results, but not computation failures. Every complete scenario fingerprint includes its financial state; updated inputs start a new cache.

These records distinguish changes during repair, initialization and subsequent search. They do not independently quantify the decoder's advantage over another appliance-assignment policy. The planned model/control comparisons are needed for broader causal claims.

## 6. Source and time provenance

Audit output retains original UTF-8 JSON text and its file hash, normalized input, Python version, and hashes of all V3 Python modules. A real local Git checkout records HEAD and dirty status. When no checkout is available, the commit is explicitly unknown. Optional `--source-commit <full hash>` records a caller-declared revision and marks it unverified; it does not claim the working files match that revision.

`work.elapsed_seconds` measures precheck, initialization, repair, search and final verification on an already parsed scenario. The CLI additionally records `elapsed_validation_and_search_seconds`, from raw-input validation through completed planning. It excludes input-file reading, provenance collection and JSON serialization. The broad 5-second engineering target still requires evaluation across the declared core experiment; one fast example cannot establish it.

## 7. Python API and checks

```python
from pathlib import Path
from kuryentipid_v3.model import loads_scenario
from kuryentipid_v3.search import run_search

scenario = loads_scenario(Path("examples/v3/shared_laptop.json").read_text(encoding="utf-8"))
result = run_search(scenario, seed=0, arm="ga")
if result.final_best is not None:
    print(result.final_best.decoded.hafi)
    print(result.final_best.decoded.projected_cost_php)
else:
    print(result.status, result.precheck)
```

`SearchSettings` permits explicitly labeled custom settings for correctness tests and development. The CLI uses primary settings. Custom results must not be pooled into the primary experiment without a declared protocol change.

Run all V3 checks with:

```bash
python -m unittest discover -s tests -p "test_v3_*.py" -v
```

The [audit](STEP2_AUDIT.md) reports 152 passing tests and explains the limits of the [single paired shared-laptop check](STEP2_SMOKE.json). Tiny exact references are test support; the search never reads them or inserts their optima into a population.

For the complete planner and repair pseudocode, see [ALGORITHM.md](ALGORITHM.md). The [methodology replay results](GA_METHODOLOGY_VERIFICATION.json) record independent tiny fixture enumeration and replay of initialization, RNG, repair, elitism, final fitness and cache counts with primary settings. They are correctness tests, not new household outcomes or evidence of GA superiority.
