# Live GA application — Phase 4.3

The interface submits household inputs to a local Python API, runs the preserved Version 2 Genetic Algorithm, and displays a checked allocation or an analytical essential-budget shortfall. Successful calculations are now recorded locally, and named household configurations can be saved and reopened. Saved research examples remain separately identified. Application records do not become additional research observations automatically.

This guide describes current Phase 4.3 behavior. See the [saved-work guide](SAVED_WORK.md) for the persistence API and the [Phase 4.3 audit](PHASE4_3_AUDIT.md) for verification. The [Phase 4.2 audit](PHASE4_2_AUDIT.md) preserves the earlier integration record.

## Run the application

Use Python 3.12 or newer, as recommended for this repository. The application adds **Flask 3.1.3**, pinned in `requirements.txt`; the archived research scripts remain standard-library-only.

From the repository root, Windows PowerShell users can create an isolated environment and run the application without changing their PowerShell activation policy:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

On macOS or Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

If the correct Python environment is already active, the final two commands are simply `python -m pip install -r requirements.txt` and `python app.py`.

Open **http://localhost:8000** and leave the terminal running. Stop it with Ctrl+C. If port 8000 is occupied, run `python app.py --port 8001` and open http://localhost:8001 instead. The default listening address is `127.0.0.1`; debug mode and automatic reloading are disabled. The interface and API use the same origin.

The application stores saved work in `instance/kuryentipid.sqlite3` by default. `KURYENTIPID_DB` selects another database path; see the [PowerShell-safe setup instructions](SAVED_WORK.md#start-the-application). SQLite needs no separate database service or additional dependency.

Opening `web/index.html` directly, or using `python -m http.server`, still provides the archived research examples but cannot execute the Python GA or access saved work. Use `app.py` for those features. This is a local research demonstration using Flask's development server, not a public deployment.

## Interface workflow

1. Start with a synthetic Basic, Student, or Family profile in **Household setup**, or open an existing household from **Saved work**. Review budget, rate, billing days, fixed daily energy, and activity requirements.
2. Optionally name and save the household. **Update saved household** uses the version that was opened; **Save as new** creates a separate household. Saving settings does not run GA or assert affordability.
3. Use **Check essential budget** for the browser's preliminary check. The Python API validates every submitted request again; browser validation is not authoritative.
4. Select **Generate GA plan**. A new calculation uses seed **0**, appears as a calculated result, and is automatically recorded, including an essential-shortfall result.
5. For a feasible calculated plan, use **Adaptive recovery** to submit incurred expense, remaining days, and a prospective effective rate. The previous allocation is sent for the continuation comparison; the unchanged GA recalculates with seed **10000**, not a population warm start. Each update compares against the same starting plan and is recorded separately.
6. Open a history item in **Saved work** to inspect its original result without rerunning GA. A feasible full-cycle starting plan can be reused for an adaptive update. **Download audit JSON** exports that calculation's inputs, allocation or shortfall, diagnostics, provenance, and record metadata.

Editing inputs clears the result from the current working view; it does not change a saved snapshot. The client cancels or ignores an older request when inputs change, preventing a late response from replacing a newer draft. It reports connection, timeout, input, calculation, and storage failures instead of substituting an archived example. The client health check has a four-second timeout; calculation requests have a twenty-second timeout. A cancelled request may still finish and enter server history, but its stale response is not displayed as the current plan.

Switching result views preserves the current calculated result. Research notes always use archival evidence, even when a calculated plan is selected. Input errors appear only on the form that submitted them.

Named household settings and calculation snapshots persist across refreshes and application restarts. Unsubmitted form edits and the current view remain browser state; use **Saved work** to reopen recorded work. Updating a household does not amend past calculation inputs or results. The server does not monitor actual spending or rewrite CSV research archives. An adaptive update remains a user-supplied recalculation, not automatic monitoring or learned behavior.

## API contract

POST and PUT requests use `Content-Type: application/json`. The body limit is **64 KiB**. API responses use JSON and `Cache-Control: no-store`.

| Method and path | Behavior |
|---|---|
| `GET /api/health` | Returns service `kuryentipid`, `apiVersion: 1`, engine filename/SHA-256, GA settings, and SQLite persistence capability. |
| `POST /api/plan` | Validates inputs, checks essential affordability, runs the unchanged GA when feasible, verifies the result, and records its snapshot. |
| `POST /api/recalculate` | Performs the same calculation and recording, and evaluates continuation of the previous allocation under updated financial inputs. |

Household creation, retrieval, versioned updates, and calculation-record retrieval use the [persistence endpoints](SAVED_WORK.md#persistence-api). Those operations do not rerun GA.

The web server exposes only the interface's known static assets. It does not serve the repository's Python sources, inputs, or general directories. No CORS configuration or separate frontend server is required.

### Plan request

This complete request matches the Basic household's moderate scenario:

```json
{
  "householdId": "H01",
  "householdName": "Basic household",
  "budget": 310.46,
  "incurred": 0,
  "days": 30,
  "billingDays": 30,
  "rate": 12,
  "fixedEnergy": 0.4,
  "seed": 0,
  "activities": [
    {"id": "cooling", "name": "Cooling", "watts": 50, "minHours": 4, "targetHours": 8, "maxHours": 12},
    {"id": "lighting", "name": "Lighting", "watts": 9, "minHours": 3, "targetHours": 5, "maxHours": 8},
    {"id": "entertainment", "name": "Entertainment", "watts": 70, "minHours": 0, "targetHours": 3, "maxHours": 5}
  ]
}
```

Amounts are PHP; `rate` is PHP/kWh; `fixedEnergy` is kWh/day; activity durations are hours/day. `days` is the remaining horizon, while `billingDays` is the full cycle length. Optional defaults are `householdId: "CUSTOM"`, `householdName: "My household"`, `incurred: 0`, `seed: 0`, and `billingDays` equal to `days`. Each activity may also include a `device` text label.

An optional `savedHouseholdId` associates the calculation with a database household. This ID is separate from the model's `householdId` label. Omit it or use `null` for an unassociated calculation; the result will still enter history.

Numbers must be finite JSON numbers, not numeric strings, booleans, or null. Day counts and seeds must be JSON integers. Required activity names and IDs must be nonempty; IDs must be unique. The adapter checks:

- Positive rate and watts; nonnegative budget, incurred expense, and fixed energy.
- `1 ≤ days ≤ billingDays ≤ 366`.
- `0 ≤ minHours ≤ targetHours ≤ maxHours ≤ 24`, with positive desired hours.
- Minimum and desired hours in exact half-hour increments. Availability need not be a half-hour multiple.
- Between 1 and 20 activities, and seed between 0 and `2^32 − 1`.

The adapter also limits ordinary numeric magnitudes to `1e9` and rejects combinations outside its supported floating-point range. These are implementation guards for the local service, not empirical household assumptions or changes to the research objective.

### Recalculation request

Reuse the same household configuration and activity ordering. Supply `previousAllocationHours`, with one half-hour-aligned value per activity, and update the financial inputs. For example, make these changes to the complete request above:

```json
{
  "incurred": 169.29,
  "days": 15,
  "billingDays": 30,
  "rate": 14.4,
  "seed": 10000,
  "previousAllocationHours": [4, 5, 3]
}
```

This snippet contains the changes, not a complete standalone request. Retain `budget`, `fixedEnergy`, and `activities` from the original. The prior hours must still satisfy the same activity minimum, target, and availability constraints. This endpoint changes the financial horizon; it does not silently reinterpret an incompatible old plan after its activity definition changes.

Optional `previousRecordId` links the update to an existing feasible calculation. The API checks the previous hours and physical configuration against that record before GA runs. The link preserves history; it does not change the optimization method. See [lineage checks](SAVED_WORK.md#calculations-and-lineage).

The new rate applies only to the remaining days:

```text
continueCost = incurred + days × rate × energy(previousAllocation)
recalculatedCost = incurred + days × rate × energy(newAllocation)
```

The same incurred expense appears in both projections. It is not recomputed from the new rate. `projectedCostDifference` is continuation cost minus recalculated cost; a negative value means the revised plan spends more, potentially providing more activity fulfillment within the budget. It is a modeled comparison, not measured savings.

## Response and audit fields

Successful requests return HTTP **200**, including analytically unaffordable cases:

| Top-level field | Meaning |
|---|---|
| `status` | `FEASIBLE` or `ESSENTIAL_SHORTFALL`. |
| `input` | Normalized submitted configuration, including the seed and previous allocation for recalculation. |
| `profile` | Activity definitions, fixed energy, essential daily energy, and essentials-only HAFI floor. |
| `plan` | Allocation hours, HAFI, daily energy, projected cost, allowance, minimum cost, shortfall, computed constraint flags, and GA diagnostics. |
| `comparison` | `null` for a fresh plan; previous hours, energy, HAFI, continuation cost, affordability, cost difference, and equivalent-allocation flag for recalculation. |
| `provenance` | Engine fingerprint, Python version, UTC calculation timestamp, normalized-request hash, GA settings, and elapsed time. |
| `record` | Saved-record ID, kind, creation time, optional household name/version and previous-record association, and result checksum. |

The API returns success after recording the checked result. A storage failure has its own error response and is not reported as an essential shortfall. Reading a record returns `{record, result}`; the `result` contains the original calculation snapshot. Its `input` remains authoritative even if the associated household has since changed.

The Basic example returns `[4, 5, 3]` allocated hours, **0.855 kWh/day**, **₱307.80**, and HAFI **0.833333…**. A feasible custom result is a checked heuristic solution; the API does not certify global optimality.

If `minimumCost > budget`, the result is `ESSENTIAL_SHORTFALL` and GA is not invoked. `shortfall` is the difference. Allocation, HAFI, energy, cost, GA diagnostics, and result-check flags are null where inapplicable. An ordinary solver failure is never presented as proof that the household is unaffordable.

The adapter imports `run_ga_study_v2.py` without calling the experiment runner. It enforces this preserved engine SHA-256 before calculation:

```text
458d4f7c4e7442b37045760cbc37e0a84adb263c11cab733154b1b3d62213df7
```

The GA still uses population 50, 100 generations, tournament size 3, two elites, uniform crossover, mutation probability 0.18 with steps −2/−1/+1/+2, and the twelve-decimal lexicographic fitness comparison. The adapter independently checks the returned half-hour genes, physical bounds, HAFI, energy, and financial constraint using rational arithmetic applied to the normalized numeric inputs. A genuine budget overshoot permitted by floating-point tolerance is rejected as a solver error rather than displayed as a valid plan.

The request hash is SHA-256 of the normalized, sorted, compact UTF-8 JSON. It identifies the calculation inputs; it is not an authentication signature. Repeating a computation can produce different timestamps and elapsed times, while reopening a stored record returns its original snapshot. On-screen currency rounding does not change the values retained in the audit JSON.

The additional `record.resultSha256` checks the stored result payload, excluding its top-level record envelope. It is an integrity checksum, not an authentication signature or an optimality certificate. The [saved-work guide](SAVED_WORK.md#audit-integrity) documents its exact serialization and verification.

Audit downloads use `GET /api/records/<id>/export` and preserve its response text, including the server's numeric representation. This allows reconstruction of the saved checksum after downloading; the client validates the response without reserializing it.

## Errors

Errors have this structure:

```json
{
  "error": {
    "code": "INVALID_INPUT",
    "message": "Please check these inputs.",
    "fields": [{"field": "rate", "message": "Must be greater than zero and no greater than 1000000000."}]
  }
}
```

| HTTP status | Typical code | Meaning |
|---|---|---|
| 400 | `INVALID_JSON` | Malformed JSON or parser-limit failure. |
| 404 | `NOT_FOUND` | Unknown route, non-exposed file, or missing saved item. |
| 405 | `METHOD_NOT_ALLOWED` | Wrong HTTP method; the response includes `Allow`. |
| 409 | `VERSION_CONFLICT` | The saved household changed after its version was opened; the update is rejected. |
| 413 | `PAYLOAD_TOO_LARGE` | Body exceeds 64 KiB. |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | POST or PUT did not use `application/json`. |
| 422 | `INVALID_INPUT` | Invalid object shape, missing values, or violated input constraints. |
| 500 | `SOLVER_ERROR` / `INTERNAL_ERROR` | Calculation, validation, or request processing failed; no new accepted result is returned. |
| 500 | `STORAGE_ERROR` | Saved work could not be read or written; no successful save is confirmed. |

The API does not return tracebacks or exception details containing household inputs. The application-level failure logger records a generic error or exception class rather than the submitted financial body.

## Verification and evidence boundary

With the application dependencies installed, run:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
node --test tests/test_api_client.cjs
node --check web/api.js
node --check web/app.js
python tools/build_preview_data.py --check
```

Node is needed only for the JavaScript checks, not to run the browser application. The client tests require a Node version providing the built-in test runner, `fetch`, `Response`, and `AbortController`.

The planner tests check archived seed-zero regressions, essential shortfalls without GA execution, invalid inputs, repeatability, prospective rates, incompatible previous plans, exact boundary cases, and provenance. Flask tests include real calculations through the API and separate transport/error cases. Storage and persistence API tests check restart/readback, immutable snapshots, household version conflicts, rejected lineage, shortfall recording, and safe failures using isolated temporary databases. JavaScript client tests use controlled responses to check calculation and persistence transport, error handling, timeouts, and stale-request invalidation; they do not simulate or validate GA search.

These checks establish application integration and guard against regressions. They are **not** new household experiments, new algorithm benchmarks, field validation, or evidence of measured electricity savings. The research results and their verification procedures remain in their existing files. Phase 4.3 adds local persistence; a complete analytics dashboard, accounts, and public hosting remain outside this step. See the [Phase 4.3 audit](PHASE4_3_AUDIT.md) for the recorded checks and commit sequence.

Implementation references: [Flask quickstart and JSON APIs](https://flask.palletsprojects.com/en/stable/quickstart/), [Flask 3.1.3 distribution](https://pypi.org/project/Flask/3.1.3/).
