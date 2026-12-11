# Phase 4.3 — Saved households and calculation history

KuryenTipid now keeps household configurations and computed results in a local SQLite database. **Saved work** reopens those records after a browser refresh or application restart. The preserved GA, research datasets, and archived experiment results remain separate from this application data.

## Start the application

The installation commands are unchanged:

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open **http://localhost:8000**. SQLite support comes from Python's standard library; no additional database service or package is required.

The default database is `instance/kuryentipid.sqlite3`, relative to the repository containing `app.py`. Its directory is created when needed. The repository excludes `instance/` and common SQLite/database files through `.gitignore`; household data is not part of a normal Git commit.

To select another database for the current PowerShell session, use an absolute path:

```powershell
$env:KURYENTIPID_DB = Join-Path -Path (Get-Location) -ChildPath "instance\my-household.sqlite3"
python app.py
```

Restart the application after changing this setting. Different paths select different stores. Removing the environment setting returns subsequent launches to the default path; it does not delete a database:

```powershell
Remove-Item Env:KURYENTIPID_DB
```

## Use saved work

### Household settings

In **Household setup**, enter a household name and review the configuration. **Save household** stores a new household. After opening an existing household from **Saved work**, **Update saved household** replaces its current configuration and increments its version; **Save as new** creates a separate household instead.

Saving settings validates their types, bounds, half-hour requirements, and full-cycle financial horizon. It does not run GA and does not assert that the essential requirements are affordable. A starting configuration uses zero incurred expense and `days == billingDays`; remaining-cycle conditions are supplied through Adaptive recovery.

An update includes the version that was opened. If another update has already changed that household, the server returns a version conflict instead of overwriting it. Reopen the current version before submitting an update based on it.

### Calculation history

Every successful live plan or recalculation is recorded automatically, including an analytical essential-budget shortfall. Invalid requests and failed solver outputs are not saved as accepted results. The server records the actual checked result; there is no endpoint for uploading a client-authored result as a calculation.

Open a history item to inspect its original inputs, allocation or shortfall, metrics, and provenance. Reading it does not rerun GA. Download its audit JSON to keep a portable copy. A feasible full-cycle starting plan can be reused as the starting allocation for Adaptive recovery; the original record remains unchanged.

Household settings and calculation snapshots have different lifetimes. Updating a household changes its current settings, while earlier calculations retain their original inputs, recorded household name/version, and results. A calculation can use edited inputs, so **the record's `result.input` is authoritative for what was actually calculated**; the associated household version identifies the saved household revision at record creation, not a guarantee that every input matched that revision.

Unsubmitted form edits are still temporary browser state. Switching or reloading a page does not save a draft automatically. A calculation already running on the server may finish and enter history even if the browser cancels or ignores its response after an edit.

## Persistence API

The existing [live API contract](LIVE_APP.md) still applies, including the 64 KiB JSON body limit and structured errors. The health response retains `apiVersion: 1` and adds:

```json
{"persistence": {"enabled": true, "kind": "sqlite", "schemaVersion": 1}}
```

| Method and path | Request or behavior |
|---|---|
| `POST /api/households` | Body `{name, configuration}`; returns the saved household with HTTP 201. |
| `GET /api/households` | Lists saved household summaries. |
| `GET /api/households/<id>` | Returns the current saved configuration and version. |
| `PUT /api/households/<id>` | Body `{name, configuration, expectedVersion}`; returns the updated household. |
| `GET /api/records` | Lists calculation summaries; optional `household_id` filters by a saved household. |
| `GET /api/records/<id>` | Returns `{record, result}` with the immutable result snapshot. |
| `GET /api/records/<id>/export` | Downloads the original result fields plus `record` metadata as JSON, preserving the server's numeric representation. |

Household names contain 1–80 characters after trimming. `configuration` uses the fresh-plan input schema described in the live guide. `expectedVersion` must be the positive integer version returned when the household was opened. Configuration validation errors use field names such as `configuration.rate`.

Both list routes accept `limit` (1–100, default 50) and nonnegative integer `offset` (default 0), returning `{items, total, limit, offset}`. Missing saved items return HTTP 404 with `NOT_FOUND`; outdated updates return 409 with `VERSION_CONFLICT`; storage failures return 500 with `STORAGE_ERROR`. Storage failure is distinct from mathematical infeasibility and never becomes an essential-shortfall result.

### Calculations and lineage

The existing plan and recalculation POST requests may include `savedHouseholdId` to associate the new record with a saved household. A recalculation may also include `previousRecordId`. Omit these fields or use `null` for an unassociated request.

When a previous record is linked, the API checks before running GA that it is feasible, that its allocated hours match `previousAllocationHours`, and that the activities, power/duration assumptions, fixed energy, and billing-cycle length match. Financial conditions may change. The new rate applies to remaining usage only; incurred expense stays fixed in the continuation and recalculation projections. A raw recalculation without a record link remains supported and retains its submitted previous hours.

Successful calculation responses keep their existing fields and add `record` metadata: ID, kind, creation time, optional household association and version, optional previous-record ID, and result checksum. Historical records are not amended when later calculations or household edits occur.

## Audit integrity

`record.resultSha256` hashes the stored result object, excluding its top-level `record` envelope. The serialization uses sorted keys, compact JSON, UTF-8, `ensure_ascii=False`, and `allow_nan=False`. For a record-read response, the hashed object is its `result` field. The storage layer verifies this checksum when opening or listing records and rejects changed payloads.

This is an integrity checksum, **not an authentication signature or an independent proof of mathematical correctness**. The snapshot also retains the planner's existing engine fingerprint, normalized-request hash, seed, GA settings, timestamps, and computed checks. See [storage.py](../kuryentipid/storage.py) and [planner.py](../kuryentipid/planner.py).

**Download audit JSON** uses the export endpoint and retains the response text. Reserializing a parsed result in JavaScript would turn Python floats such as `12.0` into `12`; the values would be equal, but this documented serialization checksum would change. The export preserves the representation needed to reconstruct the checksum. For a downloaded file, verify it using Python:

```python
import hashlib
import json
from pathlib import Path

snapshot = json.loads(Path("downloaded-audit.json").read_text(encoding="utf-8"))
record = snapshot.pop("record")
canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False, allow_nan=False)
assert hashlib.sha256(canonical.encode("utf-8")).hexdigest() == record["resultSha256"]
```

## Verification and scope

At completion, **59 Python test methods** and **29 JavaScript client tests** passed. The Python checks include database restart/readback, immutable history, competing household updates, rejected stale versions, shortfall records, invalid-request rejection, lineage checks, safe storage failures, and exported checksum reconstruction. Test databases are isolated from the default application store, including when `KURYENTIPID_DB` is set. The client checks include unchanged export text, export errors, timeouts, and cancellation. See the [Phase 4.3 audit](PHASE4_3_AUDIT.md) for the browser workflow and commit sequence.

```bash
python -m unittest discover -s tests -p "test_*.py" -v
node --test tests/test_api_client.cjs
python tools/build_preview_data.py --check
```

These checks verify application behavior. They do not add household observations, new algorithm benchmarks, or evidence of measured electricity savings. This phase adds one local saved-work store; accounts, public deployment, and deletion endpoints are outside its scope.
