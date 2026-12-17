# V3 household inputs and justification (Step 2)

## Scope and provenance

The three core profiles are synthetic controlled cases, inherited from the hashed archived inputs, not surveyed or metered households, national averages, income classes, or demographic estimates. Labels "basic", "student", and "family" are descriptive scenario names. All values below are unchanged from the frozen V3 inputs and original pilot. This documentation is retrospective clarification, not retroactive empirical calibration or a new experiment.

Sources of record: [household anchors](../../inputs/households.csv), [activity/method anchors](../../inputs/activity_methods.csv), [frozen core manifest](../../inputs/v3/core_manifest.json), [frozen protocol](EXPERIMENTAL_PROTOCOL.md), [archived budget literals](../../results/scenarios.csv), [Step 1 budget sensitivity](BUDGET_SENSITIVITY.md).

Philippine context: PSA's May 27, 2025 release of 2023 HECS findings (reference 2025-101, [Percentage of Households Using Electricity Increased](https://psa.gov.ph/content/percentage-households-using-electricity-increased)) reports that 94.8% of households used electricity for household consumption, approximately 26.47 million. The survey is a PSA/DOE collaboration. The provided preliminary HECS table 1 records 26.466 million of 27.924 million. These aggregates motivate the problem, not the exact wattages, daily durations, minimums, capacities, tariff, or budgets. The supplied FIES technical notes describe a survey methodology; they do not establish our household budgets.

## Profile-level constants

| Profile | Label | Fixed energy (kWh/day) | Days | Assumed rate (PHP/kWh) | Initial accrued PHP | Committed energy (kWh/day) |
|---|---|---:|---:|---:|---:|---:|
| H01 | Basic | 0.40 | 30 | 12 | 0 | 0 |
| H02 | Student | 1.20 | 30 | 12 | 0 | 0 |
| H03 | Family | 1.85 | 30 | 12 | 0 | 0 |

Fixed loads are aggregate illustrative daily estimates outside the adjustable activity objective. The original notes evoke a low-appliance household with primarily non-electric cooking (H01), refrigerator and internet loads (H02), and refrigeration plus other fixed loads (H03). No underlying measured component breakdown is available; do not invent one. Fixed energy is counted once per day and is not allocated again as an adjustable method. The effective PHP 12/kWh rate is a uniform assumption for comparisons, not an actual utility tariff or a detailed bill model.

## Original approved appliance methods

L and T denote chosen essential and desired hours/day. The method maximum U is an availability bound, not the desired duration. Power is assumed constant average input in W over allocated time. All quantities are one physical appliance, with zero reserved device-hours at start.

| Profile | Activity | Original method | Power (W) | L | T | U (h/day) |
|---|---|---|---:|---:|---:|---:|
| H01 | Cooling | Fan | 50 | 4 | 8 | 12 |
| H01 | Lighting | LED | 9 | 3 | 5 | 8 |
| H01 | Entertainment | TV | 70 | 0 | 3 | 5 |
| H02 | Cooling | Fan | 55 | 4 | 8 | 12 |
| H02 | Lighting | LED | 9 | 3 | 5 | 8 |
| H02 | Entertainment | TV | 70 | 0 | 3 | 5 |
| H02 | Study | Laptop | 55 | 4 | 8 | 10 |
| H03 | Cooling | Fan | 60 | 5 | 10 | 14 |
| H03 | Lighting | LED | 10 | 4 | 7 | 10 |
| H03 | Entertainment | TV | 90 | 0 | 4 | 6 |
| H03 | Study/work | Laptop | 55 | 3 | 7 | 10 |

Cooling, lighting and study/work have positive chosen lower bounds to exercise essential protection; entertainment has a zero lower bound to permit complete deferral under pressure. Targets and powers vary across profiles to create different assumed demands and energy trade-offs. These are experimental design choices, not health requirements, recommended schedules, actual appliance power measurements or survey-based thresholds. H03's archived washing-cycle row has no wattage and zero duration; it is excluded because weekly cycle use is not represented by the daily duration model.

For real use, obtain device model and rated input from nameplates/manuals or energy labels, measure average draw where feasible (especially cycling/variable-load devices), estimate fixed loads independently, collect household-defined activity needs and approvals, and obtain current billing information. Rated power need not equal operating mean. [Meralco energy-use calculator guidance](https://www.meralco.com.ph/residential/bright-ideas/energy-consumption-calculator) similarly recommends model, wattage and realistic usage inputs; this does not validate the illustrative numerical values.

## Shared device capacities and alternatives

The extended H02/H03 model adds the approved entertainment-laptop method at 55 W with U=3/4 hours per day, respectively, without adding appliances. Both arms enforce identical physical caps for a matched case. Neither TV nor study method is removed. For the 11-hour loose capacity, H02 study target + entertainment target = 8+3 and H03 = 7+4. For binding capacity, essential study plus half of discretionary study gives H02 4+(8-4)/2=6 and H03 3+(7-3)/2=5. The original study-method cap remains 10 h/day even when aggregate laptop capacity differs. All other device aggregate limits equal their original availability. H01 has no laptop and serves as an unchanged-input check.

These are aggregate daily constraints. They do not prove clock-time feasibility or equivalent cooling/entertainment quality.

## Arithmetic cross-check of original restricted profiles

E_min = E0 + sum(P_i L_i/1000); E_des = E0 + sum(P_i T_i/1000) using original single methods and original availability (all desired durations physically possible before the new binding regimes). H01 for example: E_min = 0.40 + 50*4/1000 + 9*3/1000 + 70*0/1000 = 0.627 kWh/day. E_des = 0.40 + 50*8/1000 + 9*5/1000 + 70*3/1000 = 1.055 kWh/day. Core budgets use these original energies, not the V3 extended-model optima.

| Profile | Essential adjustable kWh/day | Essential total kWh/day | Desired adjustable kWh/day | Desired total kWh/day | Essential PHP/30d | Essential HAFI |
|---|---:|---:|---:|---:|---:|---:|
| H01 | 0.227 | 0.627 | 0.655 | 1.055 | 225.72 | 36.67% |
| H02 | 0.467 | 1.667 | 1.135 | 2.335 | 600.12 | 40.00% |
| H03 | 0.505 | 2.355 | 1.415 | 3.265 | 847.80 | 37.50% |

## Separate catalog illustration (not a fourth core household)

Archived [catalog input](../../inputs/v3/catalog_household.json) and [sequential results](STEP4_RESULTS.md) document model labels from the provided appliance catalog. The archive declares these ratings or estimates, not measured demand. Manufacturer datasheets and measured use were not independently recovered in Step 2. Step 6 retrospectively checked published specifications, found two conflicting ratings, and documented the consequences without changing archived values: see [External Validity and Evidence Register](EXTERNAL_VALIDITY.md). The sources corroborate rating plausibility, not actual average draw.

| Appliance | Model label recorded in Step 4 | Archived rating/estimate | Role | Resource cap h/day |
|---|---|---|---|---:|
| Fan | Midea MF-16FS10N | 55 W | Cooling | 4 |
| Window AC | Carrier WCARK006EECG | 465 W | Cooling | 4 |
| LED | Philips 9 W E27 | 9 W | Lighting | 8 |
| TV | Samsung UA43N5003 | 70 W | Entertainment | 5 |
| Rice cooker | Hanabishi HJC10SS | 400 W | Rice cooking | 1 |
| Refrigerator | Condura CPR90TD | 0.54 kWh/day | Fixed | n/a |

Cooling (4/8), lighting (3/5), entertainment (0/3), rice cooking (0.5/1) essential/desired hours per day are assumed. Fan method limit is 12 h but resource cap is 4 h; AC 4 h, LED 8 h, TV 5 h, rice cooker 1 h. Catalog budget PHP 650, 30 days and rate PHP 12/kWh are assumed. The refrigerator is represented only as fixed energy and is not credited as an adjustable activity. The independently reviewed published values differ for the AC (465 W retailer vs. 460 W DOE/manufacturer) and refrigerator (0.54 vs. 0.47 kWh/day retailer/manufacturer). These discrepancies are explicitly retained in the evidence register. Catalog data do not validate the synthetic profiles or demonstrate real bill savings.

## Verification

From repository root: `python tools/verify_v3_household_inputs.py`. The read-only verifier checked the archived CSV SHA-256 values from the frozen manifest; all 30 logical cells and 27 unique scenario inputs against their profile and method anchors; essential and desired energy and nine budget literals using exact rational arithmetic; alternate approval, shared cap, quantity and reservation rules. See [verification record](HOUSEHOLD_INPUT_VERIFICATION.json). No optimizer inputs, settings, or results were changed. The archived research engine need not be rerun for this documentation revision.
