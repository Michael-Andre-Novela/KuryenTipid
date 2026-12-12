# V3 step 1 — versioned inputs and exact appliance decoder

This step implements the first correctness gate from the [Phase 4.4 design](SCOPE.md): a separately versioned input model, exact appliance assignment for specified activity totals, and essential physical/financial diagnosis. It is a Python component and command-line diagnostic. The live web application continues to use the preserved V2 engine.

The decoder answers **“What is the least-energy approved appliance assignment for these activity durations?”** The next GA step will search for the best durations. A decoder result is therefore conditionally optimal; it is not a global maximum-HAFI result.

## 1. Run the examples

Python 3.12 or newer is recommended. These components use only the standard library. From the repository root:

```bash
python -m kuryentipid_v3 examples/v3/shared_laptop.json
```

This checks essentials in a synthetic H02-derived scenario. The laptop is shared between study and entertainment, with six device-hours available per day. The essential plan needs **1.667 kWh/day**, including the declared 1.2 kWh/day baseline, and **PHP 600.12** over the remaining 30 days. Its supplied budget is PHP 732.38. These are checks of specified inputs, not results of GA search or measured household savings.

To request a particular allocation of activity time:

```bash
python -m kuryentipid_v3 examples/v3/shared_laptop.json --totals cooling=8 lighting=10 study=8 entertainment=4
```

The numbers following `--totals` are **integer half-hours**: 8 means four hours. This request gives cooling four hours, lighting five, study four and entertainment two. The decoder assigns the six combined study/entertainment hours to the available laptop. The exact conditional result is **1.795 kWh/day**, **PHP 646.20**, and HAFI **2/3**. It is an illustration of decoding a requested vector, not a claim that this vector is the best affordable plan.

The smaller [shared-device fixture](../../examples/v3/shared_device.json) corresponds to the four-row example in [MODEL.md](MODEL.md#10-hand-checkable-design-fixture):

```bash
python -m kuryentipid_v3 examples/v3/shared_device.json --totals a=1 b=2
```

It returns the verified conditional minimum of 0.12 kWh/day for 0.75 HAFI. Both example files identify their assumptions in `provenance`.

The command prints JSON and does not write application history or research results. Redirect stdout if an audit record is needed. Exit code 0 means a valid diagnostic, including genuine infeasibility; 2 means invalid input; 3 means computation failure.

## 2. Raw input schema

Use `schema_version: "kuryentipid.v3.input/1"`. The supported model is `kuryentipid.v3.aggregate/1`; an optional supplied `model_version` must match. The complete [shared-laptop example](../../examples/v3/shared_laptop.json) is a copyable input template.

| Record | Required fields | Meaning |
|---|---|---|
| Scenario | `schema_version`, `scenario_id`, `provenance`, `budget_php`, `incurred_php`, `remaining_days` | Version, stable ID, origin/assumptions, whole-cycle budget, expense already incurred and days left |
| Prospective rate | `rate_php_per_kwh` when days remain | Positive effective rate for the remaining horizon |
| Baseline energy | Optional `fixed_energy_kwh_day`, `committed_energy_kwh_day`, default zero | Disjoint daily energy components charged once alongside adjustable energy |
| Activity | `activity_id`, `essential_hours`, `desired_hours` | Essential and target duration; `0 <= essential <= desired <= 24`, with positive target |
| Appliance or homogeneous pool | `appliance_id`, `quantity`, `available_hours_per_unit`, `reserved_device_hours`, `physical_unit_ids` | Gross availability and device-hours already reserved for other uses; physical-unit count must equal quantity |
| Method | `method_id`, `activity_id`, `appliance_id`, `approved`, `max_hours_day`, `average_watts` | An approved way of serving an activity using one unit of one physical resource |

`activities`, `appliances` and `methods` are arrays and default to empty. Empty activities give a baseline-only check. Activity, appliance and method IDs are unique within their respective collections. IDs contain 1–64 ASCII letters, digits, underscores or hyphens. Physical-unit IDs are unique across all appliance records, preventing the same declared unit from appearing in two pools. A method must reference existing activity and appliance IDs. Two methods using the same resource must reference the same appliance record.

`reserved_device_hours` is a total across the pool, not a per-unit amount. Net half-hour capacity is `2*(quantity*available_hours_per_unit-reserved_device_hours)`. Reservations cannot exceed gross availability. Availability and reservations must be on the half-hour grid. Pool units must be interchangeable under the input assumptions; different units should have separate resource records.

Numeric amounts may be decimal strings, integers or finite decimal values. JSON decimal tokens are read through `Decimal` before conversion to `Fraction`. Python callers should prefer decimal strings or `Decimal`; an already-rounded Python float cannot recover lost original digits. `remaining_days` and `quantity` require actual nonnegative integers, not booleans or decimal values such as `1.0`. Approval requires a boolean. All duration fields must use half-hour increments, and a method or per-unit availability cannot exceed 24 hours.

Unknown fields, duplicate JSON keys, duplicate IDs, invalid references, nonfinite/negative numbers and unsupported versions are rejected. To keep accepted values serializable and avoid extreme rational conversions, numeric representations are limited to 100 integer/coefficient digits and decimal exponents from -100 to +100. These are implementation resource limits, not empirical household limits.

Financial exhaustion and impossible physical requirements are valid scenarios to diagnose. Thus `incurred_php > budget_php`, zero available capacity and an activity with no approved route do not become generic schema errors. For a completed cycle (`remaining_days=0`), the rate may be omitted or null; a provided rate must still be a valid positive value.

The schema checks declared identities and arithmetic. It cannot infer that two different names refer to the same actual device, validate real comfort equivalence, or detect consumption a caller has mislabeled in both baseline components. Accurate inventory, approval and disjoint-load declarations remain input assumptions.

## 3. Processing and exactness

The implementation follows the [derived model](MODEL.md):

1. `model.py` validates raw inputs and produces immutable, ID-sorted records with integer half-hours and exact rational values.
2. `decoder.py` maps the requested totals into activity, method and appliance nodes. It scales rational kWh costs to integers without rounding.
3. `flow.py` computes minimum-cost flow using shortest augmenting paths and residual reverse edges. Reverse edges allow earlier assignments to be reallocated when shared capacity requires it.
4. `verify.py` separately recomputes activity bounds, approvals, physical usage, HAFI, energy and projected expense from the decoded method matrix.
5. The decoder also rechecks the flow witness and residual optimality. A fixed-value flow with an improving negative-cost residual cycle is rejected as a computation failure. Physical failure requires a valid minimum-cut certificate, including method-capacity edges.

The flow facts are supported by Williamson (2019), Chapter 5, as cited in [MODEL.md](MODEL.md#sources-for-mathematical-foundations). The mapping to household activity allocation is the project's explicit derivation. The separate direct-enumeration reference in `tests/v3_reference.py` imports no production model, decoder, flow solver or evaluator.

This describes the isolated decoder delivered in Step 1. The GA, repair procedure, and search-time cache were implemented and audited in Step 2. The later experiments and current application status are summarized in the [repository README](../../README.md).

## 4. Public Python API

```python
from pathlib import Path
from kuryentipid_v3.model import loads_scenario
from kuryentipid_v3.decoder import precheck, decode

scenario = loads_scenario(
    Path("examples/v3/shared_device.json").read_text(encoding="utf-8")
)
essentials = precheck(scenario)
assignment = decode(scenario, {"a": 1, "b": 2})
```

Call `parse_scenario` or `loads_scenario` at the boundary; dataclass constructors are internal normalized representations and do not repeat parsing validation. `decode` requires every activity ID exactly once, with an integer total inside its essential/target bounds. It does not clip, repair or reinterpret a request. Completed cycles use `precheck` and cannot receive a new allocation.

| Status | Meaning |
|---|---|
| `FEASIBLE` from `precheck` | Essentials have a physically valid minimum-energy allocation and fit the supplied budget. |
| `FEASIBLE` from `decode` | The specified totals have a verified minimum-energy appliance allocation. Inspect `within_budget`: physical feasibility alone does not mean affordability. |
| `ESSENTIAL_SHORTFALL` | Physical essentials are possible, but their minimum projected cost exceeds the budget. |
| `AGGREGATE_PHYSICAL_INFEASIBLE` | The requested service cannot fit declared methods/capacities. Includes requested/delivered units, affected activities and cut edges. No partial allocation is presented as the requested plan. |
| `BASELINE_ONLY_FEASIBLE` / `BASELINE_ONLY_SHORTFALL` | No adjustable activities; compare fixed/committed cost with budget. HAFI is undefined. |
| `COMPLETED_CYCLE` | Report already incurred cost and any budget overrun, with no division by remaining days. |
| `COMPUTATION_FAILURE` | The solver raised an error or its witness failed verification. This is not an infeasibility diagnosis. |

For a physical failure, essential minimum expense and monetary shortfall remain undefined. For a financial shortfall, the returned essential allocation is a diagnostic witness of the minimum required cost; it is not an affordable recommendation.

## 5. Audit output

The CLI labels output `kuryentipid.v3.diagnostic/1` and records the operation, status, model version, normalized-scenario SHA-256, Python version and implementation-file hashes. Exact result values use integer numerator/denominator pairs. `summary` contains rounded decimal strings for readability; it is not used for affordability or optimization comparisons.

`normalized_input` is an audit representation with half-hour counts and rational pairs. It is deliberately not a raw hours-based input template. Reuse the original example/input structure for new requests; do not re-import normalized counts as hours.

Records contain enough information to distinguish changes in budget state, approvals, rates, resource capacity and source code. They are independent of the V2 SQLite history because this step introduces no app/database integration.

## 6. Run the correctness checks

```bash
python -m unittest discover -s tests -p "test_v3_*.py"
```

Coverage includes input validation, residual rerouting, independent method enumeration, minimum-cut certificates, equivalent conditional optima, exact budget boundaries, zero power, reserved capacity, baseline/completed states, and deliberately corrupted solver witnesses. CLI tests exercise the actual command, serialization and examples. Counts and the preservation/commit record are in [the step audit](STEP1_AUDIT.md).

These tests establish correctness on declared fixtures. They are not GA experiments, population evidence, or a scalability benchmark. The next step is implementing the specified GA and its contribution logs on top of this checked component.
