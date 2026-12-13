# Version 3 literature evidence and bounded research gap

**Phase:** 4.4, design specification. **Evidence checked:** 12 December 2026. **Status:** proposed extension; no Version 3 experiments have been executed in this phase.

This register selects ten relevant studies; the course paper still requires at least 15 references, including algorithmic and mathematical foundations. The supplied packet and Gemini synthesis were treated as leads. Claims below were checked against the supplied Joo PDF or primary publisher records. An abstract establishes what it describes, not what the full paper omits.

## 1. What the closest studies already establish

| Source and inspected evidence | Supported finding | Implication for KuryenTipid |
| --- | --- | --- |
| **R1: Joo and Choi (2017).** Supplied full paper; Section III, journal pp.21–23; Figure 3; simulation setup. | MILP schedules appliances against a multi-day bill target. Equation (18) uses target cost minus incurred cost; Equation (29) uses target energy minus consumed energy. The formulation has hard appliance constraints and bounded thermal relaxation. Figure 3 checks feasibility and consumer acceptance. | Remaining-budget subtraction, bill targets, and feasibility checks have explicit precedent. The proposed activity-duration and shared-capacity model needs its own comparison; “earlier systems lack essential constraints” would misdescribe this paper. |
| **R2: Khan, Javaid and Khan (2018).** Publisher abstract and highlights. | An evolutionary comfort algorithm uses time- and device-based priorities within specified daily budgets. | Budget-constrained service/comfort maximization and priorities are established ideas. The abstract does not establish this project's method-substitution or shortfall procedure. |
| **R3: Baldovino and Carlos (2022).** Full IEEE conference paper supplied by the user; methods, constraints, results and conclusion inspected. | A MATLAB GA minimizes daily energy use before converting it to monthly consumption for ten appliance categories and recommends daily category operating hours. It uses category-importance rankings and household consumption/income inputs, with a Philippine NCR case. The paper reports 38.43% and 20.94% consumption reductions for middle- and high-income cases. | This is a close local comparator. GA-based appliance-category hour recommendations for Philippine households cannot be presented as new. The reported formulation focuses on monthly consumption and category-level hours. It does not describe KuryenTipid's half-hour activity totals, approved appliance alternatives, shared appliance capacities, explicit essential affordability shortfall diagnosis, or sequential replanning with accrued expenses and changing prospective rates. Table II summarizes Ionescu et al. [4] in the literature review. Section IV.B describes the authors’ own GA. |
| **R4: El Makroum et al. (2023).** Publisher full-text Sections 2.1–2.4, particularly Equations (2), (6) and (7). | The GA schedules appliance start/end times over 288 five-minute slots. Required cycle duration is preserved; shiftable and non-shiftable loads are distinguished, with measured household profiles informing behavior. | This is a concrete scheduling comparator. KuryenTipid will allocate aggregate durations and method assignments. Its outputs will not certify an executable clock-time schedule. |
| **R5: Tabanêz Patrício et al. (2026).** Publisher abstract and methodology, Section 3.2. | A GA recommends next-day 15-minute appliance activation slots using non-optimizable-load and PV forecasts, tariff inputs and user-defined operating constraints, with an interface. | User-configured GA advice and interfaces have precedent. A 30-day evaluation does not make the decision horizon a monthly remaining-budget allocation model. |
| **R6: Malakhatka et al. (2025).** Publisher full-text EMS description, Figure 8 and Equations (1)–(3). | Dishwasher recommendations are recalculated every five minutes for electricity cost, emissions, or both. Users may disregard advice; the system includes smart-plug and web-interface components. | Repeated advisory optimization is established. The proposed sequential experiment must test its own remaining-budget decisions; neither advisory behavior nor recalculation alone establishes novelty. |

### Context and experimental motivation

**R7, Mendoza et al. (2019),** constructs a Philippine multidimensional energy-poverty index and reports associations with income poverty. Its publisher abstract supports the relevance of affordability and energy services; it does not prescribe essential activity hours, wattages, or a representative KuryenTipid household.

**R8, Barsanti, Yilmaz and Binder (2024),** links activity patterns and appliance use in an activity-based demand model. The publisher abstract supports modeling household heterogeneity. It does not validate exclusive appliance substitution or the proposed shared device-hour equation.

**R9, Gonzaga and Ihara (2026),** examines passive measures, fan use and air conditioning in Philippine building simulations. The publisher abstract relates comfort to building and environmental conditions. It supports caution about substituting cooling methods: equal credited activity duration must not be interpreted as equal thermal comfort.

**R10, Blonsky et al. (2022),** compares heuristic, deterministic and stochastic home-energy controls under forecast and model uncertainty. Its publisher abstract and section excerpts motivate testing decisions against imperfect inputs. They do not establish an optimal reserve percentage or turn a deterministic budget buffer into robust optimization.

## 2. Research question and intended contribution

**Proposed question:** Under a remaining electricity budget, when do household-approved alternative methods and shared appliance capacities change attainable activity-duration fulfillment, essential-needs affordability, and the quality of sequential recommendations?

The proposed study will formulate these decisions on a half-hour grid, preserve declared essential durations, and distinguish aggregate physical infeasibility from a quantified financial shortfall. It will evaluate GA-based allocation using HAFI, energy and projected expense, alongside distribution of discretionary fulfillment and changes between successive plans. It will separate the effect of the richer model from the effect of evolutionary search.

This evaluation opportunity does not establish that no existing work combines these features. The supplied full text for R3 narrows the comparison to monthly consumption minimization and category-level daily-hour recommendations. In the inspected R1 and R3 formulations and cited sections of R4–R6, the specific combination studied here was not identified: approved method alternatives assigned against shared device capacities, a physically and financially certified essential floor, and simulated repeated replanning from accrued expenses at a changed prospective rate. R2 remains an abstract-level comparison, and broader novelty claims require a systematic literature search.

Manual inputs and synthetic profiles support the proposed household decision aid. Simulation alone cannot establish adoption, population-wide savings, comfort, or welfare improvement.

## 3. Traceability from features to evidence

“Motivation” below means a source supports the reason to investigate a feature. “Derivation” means the mathematical statement must follow from this project's explicit assumptions. Neither label establishes experimental effectiveness.

| Feature | Basis and appropriate claim | Required evidence from the project |
| --- | --- | --- |
| **F01–F02: multiple accepted methods per activity** | R3 establishes category-level operating-hour recommendations; R5 establishes user-configurable flexible-load scheduling; R8 supports activity-based modeling; R9 cautions against comfort equivalence. The exclusive duration-credit rule is a model definition. | Compare restricted and extended method sets with identical budgets, essentials, targets and physical inventory. Report cases with no benefit as well as improvements. |
| **F03: hard essential activity durations** | Existing V2 requirement, motivated by affordability context R7. Required durations are household declarations or explicit scenario assumptions. | Verify every lower bound independently and report the HAFI floor; do not claim universal minimum needs. |
| **F04: shared appliance capacities** | Resource conservation derives the aggregate capacity constraint. R8 motivates realistic accounting but does not prove that equation. | Show contested resources cannot be counted twice; test quantities, method caps and binding bottlenecks. |
| **F05: exact physical/financial diagnosis** | Network-flow theory and a proved mapping provide the mathematical basis. R1 already contains feasibility checking. | Validate the flow certificate and minimum essential energy against independently solved small cases; distinguish capacity failure from insufficient money. |
| **F06: sequential remaining-cycle updates** | R1 supports incurred-cost accounting; R6 supports repeated recommendations. The update rule follows financial accounting. | Use a prior plan, accumulated realized cost and matched external disturbances across policies, without future information. |
| **F07: optional priority sensitivity** | R2/R3 support considering priorities. Equal-weight HAFI stays primary; alternative weights are an explicitly separate modeling choice. | Report changed allocations and objective definitions without relabeling weighted scores as equal-weight HAFI. |
| **F08: distribution/fairness metrics** | The archived V2 proportional comparison motivates examining fulfillment distribution. A separate mathematical source is needed for any adopted standard index. | Report minimum discretionary fulfillment beside its mean; handle undefined denominators/all-zero discretionary vectors explicitly. |
| **F09/F11: reserve and consumption sensitivity** | R10 motivates uncertainty tests. Reserving part of the margin above essential expense is a proposed policy, not an empirically established optimum. | Compare fulfillment cost and budget breaches under declared perturbations. Distinguish prospective rate changes from deviations in adjustable-load consumption. |
| **F10: recommendation stability** | R6 supplies advisory context. The proposed duration/method-change measures are project-defined diagnostics. | Record both changed activity totals and changed appliance assignments, including equivalent optimal assignments. |
| **F12–F13: inventory and energy accounting** | R4/R5 distinguish load categories. Inventory identifiers and disjoint energy accounting enable the model; a cycle model is not established by adding a fixed energy amount. | Prevent duplicate physical resources and fixed/committed energy; expose quantities and assumptions. |
| **F14–F16: saved work, manual input and dashboard** | Software support for usability and traceability; R5/R6 provide interface precedents. Saved households/history already exist in Phase 4.3. | Preserve existing records; label new inputs, historical results and future research outputs accurately. These are not standalone algorithmic novelty claims. |

## 4. Corrections carried forward from the audits

The latest Gemini synthesis predates the full-text Joo check. Its statement that the inspected studies do not demonstrate remaining-budget subtraction is superseded by R1 Equation (18). Its broader assertion that existing formulations do not integrate all proposed features is unsupported by the incomplete review. The revised research question above replaces that assertion.

The synthesis groups all F01–F16 as unvalidated additions, although essential protection has V2 evidence and saved work is implemented. Inventory and disjoint energy accounting are model prerequisites even if their interface comes later. An optional weighting sensitivity remains separate from the primary objective; no extra instructor-approval requirement is inferred.

The Claude and Gemini documents are review inputs, not V3 experimental replications. The supplied R3 full text resolves the previous access limitation and clarifies the distinction between Table II (prior work) and Section IV.B (the authors’ method). It supports a more specific comparison while leaving the broader novelty question open.

## 5. Selected references and access record

**R1.** I.-Y. Joo and D.-H. Choi, “Optimal Household Appliance Scheduling Considering Consumer’s Electricity Bill Target,” *IEEE Transactions on Consumer Electronics*, 63(1), 19–27, 2017. [DOI](https://doi.org/10.1109/TCE.2017.014666). Full PDF supplied by the user; PDF pages 3–5 correspond to journal pages 21–23. This close comparator is still less than ten years old on the review date.

**R2.** A. Khan, N. Javaid and M. I. Khan, “Time and device based priority induced comfort management in smart home within the consumer budget limitation,” *Sustainable Cities and Society*, 41, 538–555, 2018. [DOI](https://doi.org/10.1016/j.scs.2018.05.053). Publisher abstract/highlights inspected.

**R3.** Renann G. Baldovino and Justin Bernard A. Carlos, “A GA Optimization Model for the Appliance Category-based Electricity Consumption of Philippines Households,” in *2022 IEEE International Conference on Artificial Intelligence in Engineering and Technology (IICAIET)*, 2022. DOI: [10.1109/IICAIET55139.2022.9936802](https://doi.org/10.1109/IICAIET55139.2022.9936802). Full conference paper supplied by the user and reviewed. It reports ten appliance categories and monthly consumption reductions for middle- and high-income cases.

**R4.** R. El Makroum, A. Khallaayoun, R. Lghoul, K. Mehta and W. Zörner, “Home Energy Management System Based on Genetic Algorithm for Load Scheduling: A Case Study Based on Real Life Consumption Data,” *Energies*, 16(6), 2698, 2023. [Publisher full text](https://www.mdpi.com/1996-1073/16/6/2698). DOI: 10.3390/en16062698.

**R5.** J. Tabanêz Patrício, F. Januário Silva, R. Amaral Lopes, N. Amaro and J. Martins, “A Genetic Algorithm-Based Home Energy Management Framework for Optimizing User-Dependent Flexible Loads,” *Energies*, 19(1), 80, 2026. [Publisher full text](https://www.mdpi.com/1996-1073/19/1/80). DOI: 10.3390/en19010080. Online publication: 23 December 2025; journal issue: 2026.

**R6.** E. Malakhatka et al., “Optimal time recommendation model for home appliances: HSB living lab + dishwasher study,” *Energy Efficiency*, 18, article 3, 2025. [Publisher full text](https://link.springer.com/article/10.1007/s12053-024-10290-1). DOI: 10.1007/s12053-024-10290-1. Online publication: 28 December 2024; journal issue: 2025.

**R7.** C. B. Mendoza Jr., D. D. D. Cayonte, M. S. Leabres and L. R. A. Manaligod, “Understanding multidimensional energy poverty in the Philippines,” *Energy Policy*, 133, 110886, 2019. [DOI](https://doi.org/10.1016/j.enpol.2019.110886). Publisher abstract/highlights inspected.

**R8.** M. Barsanti, S. Yilmaz and C. R. Binder, “Informing targeted Demand-Side Management: Leveraging appliance usage patterns to model residential energy demand heterogeneity,” *Energy and Buildings*, 321, 114639, 2024. [DOI](https://doi.org/10.1016/j.enbuild.2024.114639). Publisher abstract/highlights inspected.

**R9.** M. C. E. Gonzaga and T. Ihara, “Evaluation of passive and non-refrigerant-based cooling strategies on thermal comfort and electricity consumption in hot-humid Philippine households,” *Building and Environment*, 287, 113852, 2026. [DOI](https://doi.org/10.1016/j.buildenv.2025.113852). Publisher abstract/highlights inspected; online-first 2025, journal issue 2026.

**R10.** M. Blonsky, K. McKenna, J. Maguire and T. Vincent, “Home energy management under realistic and uncertain conditions: A comparison of heuristic, deterministic, and stochastic control methods,” *Applied Energy*, 325, 119770, 2022. [DOI](https://doi.org/10.1016/j.apenergy.2022.119770). Publisher abstract and section excerpts inspected.

Before submission, finalize canonical citation exports, add the foundations actually used, and review newly available full texts. Unselected packet sources retain their original evidence limitations. The R3 full text should be cited in the manuscript's related-work discussion and used to state the bounded comparison above.
