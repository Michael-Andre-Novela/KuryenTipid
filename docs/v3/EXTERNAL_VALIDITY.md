# Step 6 — Philippine context, appliance evidence, and external validity

Reviewed December 17, 2026 against published Step 5 commit `2ada42796d549ebc8ba092142d8a6733a6f125f8`. This is a retrospective evidence review, not the original source collection or empirical calibration. The local copies of the manuscript, earlier input/results documents, archived catalog input/ledger/design/summary, core manifest/artifact manifest, budget summary, and four figures were matched to the published Git blob hashes. No input, run archive, or optimizer code was changed.

## 1. National relevance and tariff context

| Evidence | Reported value | Relevance | Not established |
|---|---:|---|---|
| PSA/DOE 2023 HECS release, 2025-101 | 94.8%; about 26.47 million households use electricity for household consumption | National relevance | Use hours, wattage, budget distributions |
| PSA 2020 CPH, Table 3 | 77.9% fan/other cooling equipment | Cooling category | Fan models, duration or need |
| Same 2020 CPH | 75.7% TV | Entertainment category | Entertainment hours or substitution acceptance |
| Same 2020 CPH | 46.2% refrigerator/freezer | Fixed-energy load category | Actual daily energy |
| Same 2020 CPH | 19.8% personal computer (desktops, laptops, etc.) | Study/work device category | Laptop-specific ownership or shared cap |
| Same 2020 CPH | 16.4% AC | Supplementary cooling method | Equivalence of fan and AC |
| Meralco typical residential rate, Apr and May 2025 | PHP 13.0127 and 12.2628/kWh | Dated example of a changing tariff near the modeled PHP 12/kWh | Iligan, Butuan, other utility rates or an individual bill |

The CPH figures describe reported devices in working condition among the tabulated 26,374,653 households. PSA's release explains the exclusions and sample questionnaire method. These are marginal presence rates from 2020, not joint appliance bundles or a 2023 HECS appliance distribution. The 2023 HECS electricity-use statistic is a different survey/year. Do not combine the figures to derive profile probabilities. PHP 12/kWh is an assumption from the original pilot. The later review identifies a contextual comparison; it does not imply that Meralco was the original source or justify a nationwide or local tariff claim. The model treats cost as linear in energy at a prospective effective rate: actual bills may include fixed charges, discounts, varying billing periods and other adjustments. Actual utility statements should be used in deployment.

Sources:
- Philippine Statistics Authority, [Percentage of Households Using Electricity Increased](https://psa.gov.ph/content/percentage-households-using-electricity-increased), ref. 2025-101, May 27, 2025.
- Philippine Statistics Authority, [More than 50 million have Access to the Internet (2020 Census of Population and Housing)](https://psa.gov.ph/system/files/phcd/SR%20on_Household%20Conveniences.pdf), special release 2023-73, PDF dated July 3, 2023, Table 3. [Web release](https://psa.gov.ph/content/more-50-million-have-access-internet-2020-census-population-and-housing) posted July 4, 2023.
- Meralco, [Lower Rates this May 2025](https://www.meralco.com.ph/media/advisories/lower-rates-may-2025), May 13, 2025.

## 2. Evidence register: supplementary catalog example only

Model labels are recorded in [original sequential results](STEP4_RESULTS.md) and [household input explanation](HOUSEHOLD_INPUTS.md); values are unchanged in [archived catalog input](../../inputs/v3/catalog_household.json). The historical input does not contain source URLs, specific physical serial numbers or original catalog-access dates. The links below, checked December 17, 2026, independently corroborate or conflict with the recorded ratings; they cannot establish the exact sources used at the original run.

| Appliance / model label | Archived value | Independently checked source | Interpretation |
|---|---:|---|---|
| Midea MF-16FS10N fan | 55 W | [Midea Malaysia 2023 catalog, vol. 17, p. 27](https://www.midea.com/content/dam/midea-aem/my/catalogue/vol-17-2023/vol-17/Midea-Catalogue-Vol-17-SA-May-12-Lowres.pdf#page=27): 55 W | Model-level manufacturer match, Malaysian catalog, not Philippine ownership or measured speed-specific draw |
| Carrier WCARK006EECG AC | 465 W | [Robinsons Appliances](https://robinsonsappliances.com.ph/products/carrier-wcark006eecg): 465 W; [DOE January–June 2024 air-conditioner labels, row 310](https://legacy.doe.gov.ph/sites/default/files/pdf/pelp/Attachment_B_Air_Conditioners_Issuance_Reports_Jan-Jun_2024.pdf#page=19): 460 W; [Carrier brochure, p. 6](https://strapi.carrier.com.ph/uploads/Carrier_WRAC_Omnibus_Brochure_1_1835355b54.pdf#page=6): 460 W | Conflicting published figures for same model; prefer DOE/manufacturer for label-based planning pending exact unit check. Keep archived 465 W for historical comparisons. Neither is actual duty-cycle mean. Different cooling capacity figures also appear in listings; don't resolve by assumption. |
| Philips 9 W E27 LED | 9 W | [DOE July–December 2024 lighting labels, row 612](https://prod-cms.doe.gov.ph/documents/d/eumb/3-biannual-july-1-to-december-31-2024-lighting-products-pdf#page=62), Philips LEDBright 9290024329, 9 W | Brand/base/power class match only; archived SKU not recorded |
| Samsung UA43N5003 TV | 70 W | [Samsung Philippines UA43N5003ARXXP, power specifications](https://www.samsung.com/ph/business/tvs/full-hd-tv/n5003-43-inch-full-hd-tv-ua43n5003arxxp/): 70 W maximum | Model-family match; maximum input is not typical viewing draw |
| Hanabishi HJC10SS rice cooker | 400 W | [Abenson listing SKU 168387](https://electroworld.abenson.com/hanabishi-hjc-10ss.html): 400 W; [Hanabishi model description](https://myhanabishi.com/pages/appliances-sale-philippines) confirms 1 L model with keep-warm mode | Retailer matches rating, manufacturer confirms model but not a wattage on this page; cooking and keep-warm modes differ |
| Condura CPR90TD refrigerator | 0.54 kWh/day | [Great World Appliances CPR90TD BLK](https://www.greatworldappliances.com/product/condura-cpr90td-personal-refrigerator-3-1-cu-ft/): 0.54 kWh/24h and 67 W; [Condura 2024 personal refrigerator brochure](https://condura.com/app/uploads/2024/08/2024-Condura-Brochure-Personal-Refrigerator.pdf#page=1): 0.47 kWh/24h for CPR90TD Blk | Conflicting published daily estimates; archive lacks suffix, original label and test conditions. Keep 0.54 for historical comparisons, explicitly test 0.47 as alternate assumption. Do not multiply 67 W by 24 h in addition to the daily energy estimate. |

The six archived values have matching published specifications or equivalent class figures; two have conflicting authoritative documents (AC, refrigerator). They **are not six measured average draws**. Source grades differ, and no exact LED unit was identified. One cannot establish equivalence of fan and AC comfort or laptop and TV entertainment merely by approving both. The original core H01–H03 inputs remain synthetic historical estimates, not derived or calibrated from these catalog items.

## 3. Fixed-plan sensitivity to conflicting ratings

Keep every archived allocated duration, event expense, rate and billing interval unchanged. Recompute energy per day from all method allocations; replace only the AC coefficient (465 to 460 W) and/or fixed refrigerator coefficient (0.54 to 0.47 kWh/day). For a checkpoint's AC operating duration h in hours/day, the combined daily difference is -(0.07 + 0.005h) kWh/day. Sum across its days, at the known rate per interval, plus unchanged extra expenses. This is exact arithmetic on the old plans, not a fresh GA, a retrospective optimized plan, model calibration or an estimate of real consumption.

All nine original 30-day trajectories and 27 checkpoint plans were checked. With both substitutions, the simulated costs are:

| Event | Policy | Archived PHP | Alternative PHP | Within PHP 650 allowance under alternative? |
|---|---|---:|---:|---|
| Control | Static | 593.10 | 567.00 | Yes |
| Control | One update | 648.90 | 622.20 | Yes |
| Control | Repeated | 648.90 | 622.20 | Yes |
| Rate | Static | 632.64 | 604.80 | Yes |
| Rate | One update | 571.26 | 544.08 | Yes |
| Rate | Repeated | 627.06 | 599.28 | Yes |
| Expense | Static | 658.10 | 632.00 | Yes |
| Expense | One update | 658.10 | 632.00 | Yes |
| Expense | Repeated | 630.20 | 604.40 | Yes |

For expense static and one-update, DOE AC alone yields PHP 657.20 (still over); brochure refrigerator alone yields PHP 632.90 (within); both yield PHP 632.00. Repeated yields PHP 629.60, 605.00 and 604.40 respectively. The archived breach distinction is sensitive to assumed coefficients. This makes the illustrative example more defensible: no general policy superiority or robust recovery follows from it. Since lower coefficients reduce each plan's calculated cost without changing physical allocations or HAFI, this only demonstrates what the existing plans would cost; an actual replan under the different inputs could choose other durations. The primary core experiments and their outcomes are unaffected.

Reproduce from repository root:

```sh
python -m tools.check_v3_catalog_rating_sensitivity > /tmp/catalog-rating-sensitivity.json
diff -u docs/v3/CATALOG_RATING_SENSITIVITY.json /tmp/catalog-rating-sensitivity.json
```

[Deterministic output](CATALOG_RATING_SENSITIVITY.json) includes both input SHA-256s, separate and combined alternative costs, and affordability for every row. The verifier reconstructs archived daily energy and accrued costs from method allocation counts, known rates and expenses, and reconciles every checkpoint with the ledger; it does not inspect field readings or regenerate searches.

## 4. Evidence classification and potential field validation

| Input or claim | Current basis | What additional evidence would be needed |
|---|---|---|
| Appliance categories | National statistics; engineering context | Joint inventories of actual households and supported device models |
| Core powers/fixed energy | Frozen synthetic assumptions | Nameplate/manual/energy-label readings and measured average draw in modes actually used; multi-day metering for cycling loads, distinct accounting of fixed energy |
| Essential and desired activity durations, alternative approvals, shared device availability | Controlled hypothetical values supplied to the model | Participant-defined minimums/targets, approved methods, actual daily logs and device contention; test clock-time executability |
| Rate and expense shocks, budget and factor levels | Scenario design; dated utility context | Actual effective utility rate and full bill breakdown, billing days/committed expenses, consented monthly allowance and dated expense/rate changes |
| Feasibility and exact attainment | Synthetic allocation checks, exact references, verified archive | Test new configurations; report failure categories and objective attainment, not number of seeds as number of households |
| Real savings or fulfillment | Not established | Prospective field evaluation: independent household sample; compare predicted and metered kWh/cost over same period and observed task fulfillment and preferences; matched baseline or controlled comparison accounting for weather, household size, tariff and behavioral changes |

Practical staged protocol (proposed, not performed):
1. Obtain voluntary consent, anonymize households, and collect only relevant data. Record date, tariff/provider, billing cycle, appliance model/quantity, rating source and units. Keep identity and actual bills private; only anonymized data or aggregate summaries should be shared.
2. Record daily activity durations and approved alternatives, device availability and committed/fixed loads; use relevant safe plug meters or utility readings, not electrical modifications. Distinguish measured energy from rating-derived estimates. Record missingness rather than impute undisclosed data.
3. Use actual recorded allocations to compare predicted against measured kWh and PHP; show signed/absolute errors, not just correlation. Keep the billing period and tariff consistent. Test the model on other independent households/configurations rather than refitting and evaluating on the same set.
4. If testing recommendations, monitor essential satisfaction, actual budget compliance and activity-specific fulfillment, user acceptability and completion; report consent and withdrawal, missing periods and shortfall stops. Do not claim causality from a single before/after observation.

The defensible current claim is that controlled synthetic cases test the model and its GA implementation under stated assumptions. Philippine statistics and product specifications contextualize the scenario design but do not demonstrate empirical household effectiveness. No actual household data were obtained or fabricated for Step 6.
