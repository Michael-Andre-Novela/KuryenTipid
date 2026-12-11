# Sources and assumptions

## Verified context and estimation sources

- Philippine Statistics Authority. (2025, May 27). *Percentage of households using electricity increased.* 2023 Household Energy Consumption Survey (HECS), release 2025-101. https://psa.gov.ph/content/percentage-households-using-electricity-increased — establishes national household electricity-use context (94.8% reported electricity for household consumption only in 2023), not the exact synthetic profile inputs.
- Philippine Statistics Authority. *Technical notes on 2023 Household Energy Consumption Survey.* https://psa.gov.ph/statistics/technical-notes/1684076304 — documents survey scope and sampling. It does not validate our synthetic profiles.
- Grisso, R., Walker, M. A., & Ignosh, J. (2020, February 26). *Energy series: Estimating appliance and home electronic energy use* (Publication 2901-9014). Virginia Cooperative Extension. https://www.pubs.ext.vt.edu/content/pubs_ext_vt_edu/en/2901/2901-9014/2901-9014.html — supports the energy estimation equation and explains cycling and differences between rated and actual power. This replaces the previously inaccessible US DOE webpage; do not cite the dead URL.
- Manila Electric Company. (n.d.). *Energy consumption calculator.* https://www.meralco.com.ph/residential/bright-ideas/energy-consumption-calculator — establishes appliance-level estimation as a planning aid, not guaranteed bill accuracy.

The pages above were retrieved on December 11, 2026. None establishes the exact average wattages, budget or actual daily appliance use for any of the three simulated households.

## Scholarly anchors

- Han, B., Zahraoui, Y., Mubin, M., Mekhilef, S., Seyedmahmoudian, M., & Stojcevski, A. (2023). Home energy management systems: A review of the concept, architecture, and scheduling strategies. *IEEE Access, 11*, 19999–20025. https://doi.org/10.1109/ACCESS.2023.3248502 — surveys HEMS architectures, objectives, constraints and scheduling methods.
- El Makroum, R., Khallaayoun, A., Lghoul, R., Mehta, K., & Zörner, W. (2023). Home energy management system based on genetic algorithm for load scheduling: A case study based on real life consumption data. *Energies, 16*(6), 2698. https://doi.org/10.3390/en16062698 — GA scheduling using household data, dynamic pricing, solar energy and comfort; relevant contrast with our fixed-rate duration budgeting.
- Ahmad, M., Javaid, N., Niaz, I. A., Almogren, A., & Radwan, A. (2021). A cost-effective optimization for scheduling of household appliances and energy resources. *IEEE Access, 9*, 160145–160162. https://doi.org/10.1109/ACCESS.2021.3131233 — residential appliance scheduling and peak load/cost objectives; not the same algorithm or objective as KuryenTipid.
- Lin, Y.-H., & Tsai, M.-S. (2015). An advanced home energy management system facilitated by nonintrusive load monitoring with automated multiobjective power scheduling. *IEEE Transactions on Smart Grid, 6*(4), 1839–1851. https://doi.org/10.1109/TSG.2015.2388492 — context for monitored residential energy management and multiobjective scheduling.
- Chu, P. C., & Beasley, J. E. (1998). A genetic algorithm for the multidimensional knapsack problem. *Journal of Heuristics, 4*(1), 63–86. https://doi.org/10.1023/A:1009642405419 — methodological precedent for incorporating problem-specific heuristic operators into GA; not a claim that our operator is identical.

These publications' bibliographic details were cross-checked against publisher or institutional bibliographic records. Do not infer that no prior study has considered cumulative budgets. Position our study as a distinct formulation and evaluation, not an exhaustive novelty claim. No claim about the prevalence or absence of smart meters or dynamic tariffs in Philippine households is needed.

## Synthetic inputs and limits

| Profile | Fixed energy (kWh/day) | Essential energy (kWh/day) | Desired energy (kWh/day) | HAFI floor |
|---|---:|---:|---:|---:|
| H01 basic | 0.40 | 0.627 | 1.055 | 36.67% |
| H02 student | 1.20 | 1.667 | 2.335 | 40.00% |
| H03 family | 1.85 | 2.355 | 3.265 | 37.50% |

- The input CSVs preserve the exact pilot numerical parameters. Fans (50–60 W), single-room LED task lighting (9–10 W), televisions (70–90 W) and laptops (55 W) are illustrative average power assumptions. No model-specific energy-label or measured operating power was obtained. Device ratings and actual average usage can differ substantially. Sources support the method of estimation, not these exact values.
- Fixed loads are aggregate synthetic daily quantities, not independently measured or itemized loads. H01 represents small background loads without a refrigerator; H02 and H03 assume a refrigerator, router and other minor background loads. Any suggested component composition is illustrative; do not treat it as a validated sum. Refrigerators must be modeled by cycle-adjusted average or daily energy, not maximum rated power for 24 hours.
- All profiles assume non-electric cooking and limited electrical appliance ownership. Electric cooking, air conditioning, water heating and weekly laundry cycles are excluded. The H03 laundry row is deliberately excluded and not counted in HAFI. No whole-house lighting, shared-device or scheduling claim is made. Monthly consumption ranges are 18.81–31.65, 50.01–70.05 and 70.65–97.95 kWh for the modeled loads only; these are not national household averages.
- The electricity rate of PHP 12/kWh is an assumed constant effective rate, not a current tariff quote. The model omits variable and fixed billing components, discounts and taxes as separate terms. Budgets are generated for controlled financial scenarios; they are not observed bills, income levels or affordability thresholds.
- `inputs/households.csv` removes the old unused budget fields. Version 2 `results/scenarios.csv` and `results/midcycle_runs.csv` define experimental budgets and incurred spending. The legacy file in `original_pilot/` remains archived unchanged.
- Essential and desired durations and equal HAFI weights are chosen simulation inputs. Equal weighting may favor short or low-power optional activities over additional hours of an essential activity once the minimum is satisfied. Essential durations are user-defined constraints rather than universal standards.
- No primary data were collected; this is a secondary-context-informed synthetic simulation, not empirical validation. Exact appliance and household assumptions still need validation for claims beyond the simulated cases.
