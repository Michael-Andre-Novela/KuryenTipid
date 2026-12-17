# V3 Step 7 — Reproducibility, provenance and evidence map

## What is reproduced

A fresh historical-comparison run was completed December 17, 2026. All original core, sequential, interval and budget archives remain intact; the new results are stored separately in [the dated reproduction bundle](../../v3_results/reproduction/2026-12-17/).

| Evidence | Fresh verification or execution | Result |
|---|---|---|
| Sequential | Ran the unchanged sequential experiment from a clean source checkout (197 distinct GA calls) | All 279 JSONL rows byte-identical to the decompressed historical ledger; design, summary and outages also byte-identical |
| Sequential independent check | Verifier run on both old and fresh ledgers | 279 trajectories (270 core, 9 catalog) and 20 seed-indexed outage diagnostics passed; 9 catalog records equal the historical catalog extract |
| Core references | Independently enumerated method allocations from frozen inputs | 27 references agreed; 310,527 candidate matrices before shared-capacity filtering; fresh reference-check JSON byte-identical |
| Core raw allocation verification | Read-only audit of archived seed-level artifacts | 1,620 actual stored calls, 247,914 checked allocations; 38 artifact hash/size checks now vs 37 in historical verifier (the published artifact manifest now includes the original verification JSON) |
| Interval sensitivity | Ran unchanged interval experiment, 8 cases × 2 intervals × 10 seeds | All 160 runs and 16 case/grid reference records matched every non-runtime field; exact match counts 73/80 at 30 min and 70/80 at 15 min |
| Budget supplement | Read-only verification of published sweep | PASS: 33 cases, 990 attempted calls, 900 feasible runs and 900 exact matches; 90 essential shortfalls |
| Previous review checks | Re-ran results reaggregation and fixed-plan catalog rating checks from Steps 5 and 6 | Both output JSONs byte-identical to published review records |
| Bundle verification | Reconciled file hashes, historical and fresh records, exact reference and allocation checks, sequential outcomes, interval results and supplementary checks | PASS twice; output byte-identical |

The core and budget analyses check existing archived GA records; **the full 1,620 core and 990 budget calls were not re-executed**. The core independent method enumeration is fresh; the raw-record verifier reconstructs recorded allocation/accounting checks, not all search proposals. The sequential and interval experiments were genuinely rerun. Timing fields in the interval rows were intentionally excluded from equality, not discarded from the stored fresh data. No runtime or resource-consumption comparison is made across environments. Fresh rerun seeds are not new experimental observations or household samples.

## Source and provenance

- Public repository: [Michael-Andre-Novela/KuryenTipid](https://github.com/Michael-Andre-Novela/KuryenTipid).
- Public source at start: [Step 5 commit 2ada42796d549ebc8ba092142d8a6733a6f125f8](https://github.com/Michael-Andre-Novela/KuryenTipid/tree/2ada42796d549ebc8ba092142d8a6733a6f125f8).
- Public Step 6 source after integration: [c7a3edc3fc82bc880c9e50391364dafc3bab5d3f](https://github.com/Michael-Andre-Novela/KuryenTipid/tree/c7a3edc3fc82bc880c9e50391364dafc3bab5d3f); manuscript Git blob 07d39c26f4bee0dfac855539b6b56706d1b947c3. The previous six Step 6 integration paths and original pilot CSV were byte-matched in review; Step 6 changed no experiment source or archived inputs.
- Actual local clean checkout: 66d7090b61677ca91db87ef38d3b72f22b872a44 (local Git history). This local commit did not resolve via the public GitHub commit API, so it is **not** offered as a public checkout instruction or claimed to be the original run commit. The engine, runners, inputs and relevant original archived artifacts were validated as exact blobs from the public commits. The public commits are the externally reproducible snapshot. The separate assembled validation tree used only matched public source/data files for budget and prior review verification.
- Clean checkout confirmed before and after execution; Python 3.12.16 (CPython), Linux x86_64, Intel Xeon Platinum 8573C host; standard library only for research commands. The environment and commands are recorded in [provenance.json](../../v3_results/reproduction/2026-12-17/provenance.json), including 81 byte-matched public source/data files and 11 reproduction artifact SHA-256 digests. The sequential run used one worker and the interval pilot two workers; checks ran concurrently. The original core CPU and timing metadata remain in the historical core manifest.
- Original sequential [provenance](../../v3_results/sequential/provenance.json) retains `run_source_commit: null` and `environment: null`; its publication commits and file hashes do not recover the execution revision. The freshly recorded [runner provenance](../../v3_results/reproduction/2026-12-17/sequential/runner_provenance.json) does not replace those fields. The new replay is a separate dataset, captured with the source revision available today. The fresh JSONL was gzip-compressed using a fixed mtime; its decompressed bytes are checked against both the native runner hash and the historical compressed ledger.

## Evidence directory map

| Study | Inputs | Records and verification |
|---|---|---|
| Core | [core_manifest.json](../../inputs/v3/core_manifest.json) | [Core results](../../v3_results/core/), [historical manifest](../../v3_results/core/manifest.json), [artifact manifest](../../v3_results/core/artifact_manifest.json), [exact references](../../v3_results/core/references.jsonl), [raw runs](../../v3_results/core/runs/), [independent reference verifier](../../tools/check_v3_core.py), [raw allocation verifier](../../experiments/v3/verify_outputs.py) |
| Sequential | Frozen moderate-budget cases in core manifest, [catalog_household.json](../../inputs/v3/catalog_household.json), [design](../../v3_results/sequential/design.json) | [Original archive](../../v3_results/sequential/), [runner](../../tools/run_v3_sequential.py), [independent ledger verifier](../../tools/verify_v3_sequential.py), [fresh replay](../../v3_results/reproduction/2026-12-17/sequential/) |
| Interval | Eight cases from core manifest, 30/15 min | [Original results](../../v3_results/interval_sensitivity/results.jsonl), [runner](../../experiments/v3/run_interval_pilot.py), [fresh results](../../v3_results/reproduction/2026-12-17/interval_replay.jsonl) |
| Budget | [Budget cases](../../v3_results/budget_sensitivity/cases.json), [original budget anchors](../../original_pilot/scenarios.csv) | [Budget archive](../../v3_results/budget_sensitivity/), [runner/verification](../../experiments/v3/run_budget_sensitivity.py), [Step 1 report](BUDGET_SENSITIVITY.md) |
| Step 3–6 review | Frozen inputs and outputs | [Model](MODEL.md), [mathematical verification](MATH_FORMULATION_VERIFICATION.json), [results interpretation](RESULTS_INTERPRETATION.md), [external validity](EXTERNAL_VALIDITY.md), [reaggregation](../../tools/verify_v3_results_interpretation.py), [catalog costing check](../../tools/check_v3_catalog_rating_sensitivity.py) |
| Step 7 | Public file fingerprints and new dated records | [Reproduction bundle](../../v3_results/reproduction/2026-12-17/), [comparison](../../v3_results/reproduction/2026-12-17/comparison.json), [bundle verifier](../../tools/verify_v3_reproduction.py) |

The complete public file inventory and hashes reside in the dated provenance record. An original source file can be recovered from the pinned commit rather than assumed from an unrelated later branch state.

## Reproduce it independently

Use a fresh checkout of the pinned public Step 6 source. For the initial commands, output directories must not already exist. Python 3.12 or newer is recommended, matching the recorded runtime as closely as possible. Do not use `-O` for assertion-based verifiers. Standard library suffices for the research commands; Flask is required only for the app and app regression tests.

```sh
git clone https://github.com/Michael-Andre-Novela/KuryenTipid.git
cd KuryenTipid
git checkout --detach c7a3edc3fc82bc880c9e50391364dafc3bab5d3f
git status --porcelain
unset PYTHONPATH
export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1

# Fresh sequential reproduction (does not overwrite original).
python -s -m tools.run_v3_sequential --output ../v3-sequential-reproduction
python -s -m tools.verify_v3_sequential
python -s -m tools.verify_v3_sequential --archive ../v3-sequential-reproduction
gzip -dc v3_results/sequential/trajectories.jsonl.gz | cmp - ../v3-sequential-reproduction/trajectories.jsonl
for name in design.json summary.json outages.json; do
  cmp "v3_results/sequential/$name" "../v3-sequential-reproduction/$name" || exit 1
done

# Independent exact reference enumeration and archived raw-result verification.
python -s -m tools.check_v3_core > ../core-reference-check.json
cmp v3_results/core/method_check.json ../core-reference-check.json
python -s -m experiments.v3.verify_outputs --output v3_results/core --manifest inputs/v3/core_manifest.json > ../core-raw-verification.json

# Fresh interval run; compare non-runtime fields.
python -s -m experiments.v3.run_interval_pilot > ../interval-reproduction.jsonl

# Verify original supplementary results without generating new search calls.
python -s -m experiments.v3.run_budget_sensitivity --output v3_results/budget_sensitivity --verify
python -s -m tools.verify_v3_results_interpretation > ../results-interpretation.json
cmp docs/v3/RESULTS_INTERPRETATION_VERIFICATION.json ../results-interpretation.json
python -s -m tools.check_v3_catalog_rating_sensitivity > ../catalog-rating-check.json
cmp docs/v3/CATALOG_RATING_SENSITIVITY.json ../catalog-rating-check.json
```

For the interval comparison, ignore only each run's `seconds` field, and check all other data, including case fingerprints, reference values, activity durations, seed records, proposal counts and match flags. The bundled verifier performs this comparison for the saved replay. Example comparison for a new replay:

```python
import json
from pathlib import Path
def stable(path):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    for row in rows:
        for run in row["runs"]:
            del run["seconds"]
    return rows
assert stable("v3_results/interval_sensitivity/results.jsonl") == stable("../interval-reproduction.jsonl")
```

After integration of Step 7, from the repository root:

```sh
python -m tools.verify_v3_reproduction > /tmp/v3-reproduction-comparison.json
diff -u v3_results/reproduction/2026-12-17/comparison.json /tmp/v3-reproduction-comparison.json
```

This read-only command verifies the saved replay and archived evidence, **not** a new search. When running it after later code/data changes, perform the check against a clean commit containing the Step 7 bundle and the matched source/data. A mismatch is evidence that a tracked source/data file has changed; do not update the provenance or expected hashes to make it pass without a new documented audit.

Optional full core and budget re-execution is separate and more expensive. The core runner requires a clean source checkout and a supplied source revision; the current model supports additional interval configuration and differs from some hashes in the original core execution manifest. A fresh core run should record its actual revision, not claim to use the original environment. Never overwrite historical output directories. The original core results, work counts, and reported timing figures remain as published.

## Defense and limits

The same fixed-input sequential and interval outputs were reproduced under a clean, identified research source tree with known software metadata. Independent checks validate mathematical accounting and feasibility for the recorded simulation; deterministic reproduction is not external validation or proof of universal GA optimality. No historic execution date/host/source revision was invented. The clean replay addresses the prior lack of a reproducible execution record without displacing the historical archive.
