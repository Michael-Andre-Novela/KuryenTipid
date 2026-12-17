# KuryenTipid V3 — final research audit (Step 8, condensed manuscript)

Date: 2026-12-17. Base: [published Step 7 commit 3568dab732a6682df0c476388b8cdbc00bbd1ff9](https://github.com/Michael-Andre-Novela/KuryenTipid/tree/3568dab732a6682df0c476388b8cdbc00bbd1ff9); base manuscript Git blob `23d7c373ec66ead116d4789c0bed988cfb25b64d`.

**Verdict:** The revised paper is internally consistent and suitable for defense as a controlled, synthetic CSC 171 proof of concept. The instructor's formatting/assessment requirements, novelty beyond the reviewed evidence, field effectiveness, and a standalone V3 repair-ablation experiment remain separate considerations. This audit is not instructor approval, an independent empirical validation study, or a new optimizer benchmark.

## 1. Corrected manuscript structure

The previous manuscript mixed related literature with the Introduction's subsections C and D. The standalone RRL remains its own numbered Section II in the self-contained [LaTeX manuscript](latex/main.tex). The first Step 8 revision was 11 pages; the condensed revision is seven pages including references, using the same 10 pt A4 two-column layout.

| Section | Purpose |
|---|---|
| I. Introduction | Background, problem statement/scope, explicit research question and four objectives, paper organization |
| II. Review of Related Literature | Household needs and financial constraints; GA and appliance alternatives; replanning and algorithmic foundations; synthesis and bounded gap |
| III. Methodology | Model equations, feasibility and shortfall, exact decoder, GA implementation and repair, experiment design, metrics and reproducibility |
| IV. Results and Discussion | Verified experiments, interpretations, and limitations |
| V. Conclusion | Answer to the question, key outcomes, limits and future work |
| References | 28 original records reordered by first citation |

The RRL incorporates 17 distinct references; Mendoza et al. remains cited in the Introduction, and ten further sources establish energy accounting, dated tariff context and rating evidence in Methodology. All 28 references are retained. The closest works are distinguished by their actual research focus: bill-target scheduling (Joo and Choi), budget/device-priority work (Khan et al.), Philippine category-based GA optimization (Baldovino and Carlos), flexible-load activation scheduling, and repeated recommendations. The gap is the specific evaluation of approved method alternatives, aggregate shared capacity, essential physical/financial diagnosis, and repeated planning. It is not a universal absence-of-prior-work claim.

The literature synthesis uses the existing reviewed sources and evidence register [LITERATURE_AND_GAP.md](LITERATURE_AND_GAP.md) plus the Step 6 national/device evidence review [EXTERNAL_VALIDITY.md](EXTERNAL_VALIDITY.md). The two supplied full-text comparators (Joo and Choi; Baldovino and Carlos) remain central. Abstract-level sources are treated at the level of their documented findings; no exhaustive systematic search or fresh independent full-text validation of all 28 references is claimed. No new empirical claim, bibliography entry, or external search result is introduced in Step 8.

## 2. Objective-to-evidence traceability

| Objective | Evidence | Defensible conclusion |
|---|---|---|
| Activity-centered allocation with approved alternatives and shared capacity | 15 matched cases, 27 distinct inputs; exact model references; H03 allocation table | Exact HAFI improves in 8/15 pairs, two equal-HAFI pairs use less energy, five tie. The matched cases isolate changes in approved alternatives, not a deployed GA-induced saving. |
| Essential affordability and physical failure | Minimum-cost essential allocation proof; two distinct laptop outage states (20 seed records); supplementary sweep | Feasibility requires physical assignment and sufficient funds. All 90 negative-factor calls reach shortfall before evolution. Money alone cannot replace unavailable essential physical capacity. |
| GA attainment and contribution | 810 actual paired seeds; 1,620 actual GA/control calls; exact independent references | GA 790/810 exact (97.53%); control 810/810 exact. Evolution improves HAFI in 93 runs and reaches exact in 84 of those. GA uses less measured decoder work and runtime, but is not dominant. |
| Adaptive recovery | Three core profiles × three event paths × ten seeds × three policies; 270 core trajectories | 30/90, 60/90, and 70/90 within-budget completions for static, one update, and repeated update respectively. Repeated updates still stop 20 trajectories at essential shortfalls. |
| Supporting sensitivity and provenance | 160 interval calls, 990 budget calls, nine catalog trajectories, fresh sequential and interval replay | Findings are conditional on input assumptions, grids, control design and tested events; repeatability does not establish field external validity. |

## 3. Final audit gates

| Gate | Status | Evidence or limitation |
|---|---|---|
| Research question/objectives/results aligned | PASS | RRL synthesis, objectives and conclusion use the same model/search/replanning scope. |
| Mathematical formulation preserved | PASS | All 14 displayed equations retained in mathematically equivalent form with more compact notation; essential witness, exact conditional assignment, repair termination and lexicographic HAFI/energy objective remain explicit. |
| GA algorithm/pseudocode preserved | PASS | Two algorithm minipages retained and condensed; fixed 50 candidates, 100 generations, 48 new proposals per generation, size-three tournaments, 0.18 per-gene mutation, two elites. No new method or hyperparameter changes. |
| Numeric results and figures preserved | PASS | Five retained tables and all four figures keep their original data, captions and PNGs; figure/table float positions adjusted. The redundant sequential outcomes table is replaced by Fig. 3 plus text; the repository evidence-path table is replaced by the reproduction report link. Underlying findings checked against Step 5/7 evidence. |
| RRL and citation integration | PASS | Four consolidated RRL subsections; 17 distinct cited sources; all 28 original bibliography records preserved exactly and renumbered in first-citation order. All nine figure/table labels and references resolve. |
| Input and budget assumptions disclosed | PASS | Three synthetic profiles; illustrative power, fixed loads, declared approval/duration/capacity; 0.18/0.55/1.10 illustrative budget factors; dated rate context is not local tariff calibration. |
| Essential feasibility and financial diagnosis correctly scoped | PASS | No guaranteed global GA optimum or clock-time schedule; affordability can fail, and physical infeasibility does not yield a financial shortfall number. |
| GA contribution and controls accurately described | PASS WITH LIMIT | Both GA and internal sampling control use repair. There is no V3 repair-versus-no-repair ablation; an instructor requirement for that experiment is not satisfied by the matched control or older V2 data. |
| Sequential outcome denominators | PASS | Mutually exclusive completion/over-budget/shortfall counts; 100% of repeated completed traces is not 100% of all starts. |
| External validity | LIMITED BY DESIGN | Actual household duration, service quality, kWh, bills and preferences were not measured. Catalog ratings provide retrospective plausibility context, not validation of average draw. National statistics do not calibrate scenario numbers. |
| Repeatability and provenance | PASS WITH HISTORICAL LIMIT | Step 7's 17 published integration files match the prepared package exactly; fresh replay and archived audits preserved. Original sequential execution revision/environment remain unknown. Core and budget archives verified, not fully re-executed. |
| Software V3 regression | PASS | Fresh clean local research checkout: 214 tests, all passed. Research files mapped to the prior verified public snapshot; this is not an app/UI or live deployment acceptance test. |
| Final document | PASS | Self-contained A4 two-column pdfLaTeX manuscript; seven pages, 28 references, no unresolved citations/references or overfull boxes, all pages rendered and inspected. Original template retained; confirm any instructor-specific page/heading rule before submission. |

## 4. Read-only verification performed in Step 8

- Pinned Step 7 public commit and compared all 17 integration paths' local Git blob hashes with the exact published GitHub hashes, including gzip replay and comparison files. All matched. This confirms the Step 7 package was integrated.
- Re-executed Step 7's bundle verifier with the byte-matched research/evidence tree and Step 7 replay directory. Its output was byte-identical to the published comparison JSON. It checks 81 source/data file fingerprints and 11 replay artifact hashes. Scope: saved fresh artifacts, not new optimizer calls.
- Reviewed the exact/pair/interval/sequential/budget summary outputs and their denominators. No altered experiment conclusions, metrics or values.
- Re-ran all 214 V3 unit tests in a clean local research checkout; no code modifications.
- Compared the condensed manuscript to Step 8 using structural checks: bibliography dictionary equality, exact first-citation order, unique/resolved labels, five retained table contents and four figure captions/data, all original PNGs byte-identical, 14 displayed formulas and two condensed pseudocode blocks, identical layout preamble. No scientific input or archived result changed.
- Compiled the condensed version repeatedly, including two final pdfLaTeX passes; inspected the final seven rendered pages and verified the section order and bibliography. Ordinary underfull line-spacing warnings may occur in narrow columns containing URLs; no content loss or overlaps were found.

After integration, from the repository root:

```sh
python -m tools.verify_v3_reproduction > /tmp/v3-reproduction-comparison.json
diff -u v3_results/reproduction/2026-12-17/comparison.json /tmp/v3-reproduction-comparison.json
python -m unittest discover -s tests -p 'test_v3_*.py'
cd docs/v3/latex
pdflatex -interaction=nonstopmode -halt-on-error main.tex
pdflatex -interaction=nonstopmode -halt-on-error main.tex
```

The expected verifier output is unchanged. Do not overwrite historical archives or their missing execution provenance to make a verification pass. See [reproducibility report](REPRODUCIBILITY.md) for independent rerun commands and detailed scope; [results interpretation](RESULTS_INTERPRETATION.md) maps each result to the archive; [defense guide](DEFENSE_GUIDE.md) gives precise oral answers.

## 5. Submission and defense checklist

- [x] Standalone RRL and coherent research gap; sections renumbered.
- [x] Research objectives mapped to model, experiment, result, and conclusion.
- [x] Budget derivation, household input assumptions, mathematical bounds, GA pseudocode and settings documented.
- [x] Core reference, GA outcomes, sequential outcomes, supplementary checks and reproducibility evidence retained.
- [x] 28 references cited and numbered in first-citation order; four figures and five retained tables preserved.
- [x] PDF compiles and renders with the existing course layout.
- [ ] Confirm instructor accepts Section II RRL and the resulting seven-page paper, and does not require the old four-section numbering or another format.
- [ ] If instructor requires V3 repair ablation, conduct a separately designed experiment with comparable search settings and explicit feasibility handling.
- [ ] Only claim field savings or real-household effectiveness after an independent consented empirical validation study.

No extra push, optimizer source-code modification, historical-result replacement, new household data, or fabricated validation was performed. This shorter manuscript supersedes the 11-page version for submission; the detailed Step 8 review remains a separate saved file.
