#!/usr/bin/env python3
"""KuryenTipid v2 - corrected GA pilot plus midcycle continue-vs-recalculate experiment.

Scope (unchanged from the approved research design)
  * Genetic Algorithm only. No other optimizer, no new objective, no clock-time scheduling.
  * Locked objective: maximize HAFI V(x) = (1/n) * sum_i A_i/T_i, then minimize daily energy E(x)
    (lexicographic tuple, not a weighted sum).
  * IMPLEMENTED PILOT = ONE ELECTRICAL METHOD PER ACTIVITY (one gene per activity). The general
    formulation allows several household-accepted methods per activity; method substitution is NOT
    exercised or tested here.

Inputs : ./inputs/households.csv, ./inputs/activity_methods.csv   (never written to)
Outputs: ./results/*.csv, ./results/run_manifest.json            (original pilot kept in ./original_pilot)
Run    : python run_ga_study_v2.py            (Python 3, standard library only)
"""
import csv
import hashlib
import json
import math
import platform
import random
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "inputs"
OUT = ROOT / "results"
ORIG = ROOT / "original_pilot"

# ---------------------------------------------------------------- GA parameters (unchanged from pilot)
POP_SIZE = 50
GENERATIONS = 100
TOURNAMENT = 3
ELITES = 2
MUT_P = 0.18
MUT_STEPS = (-2, -1, 1, 2)
SEEDS = tuple(range(30))
MID_SEED_OFFSET = 10000          # recalculation GA uses seed MID_SEED_OFFSET + initial-plan seed
FITNESS_DECIMALS = 12            # both fitness components are rounded (tie handling)
TOL = 1e-9

# ---------------------------------------------------------------- scenario definitions (unchanged)
# (type, factor f, incurred, remaining days). B = round(30*R*(Emin + f*delta), 2)
PILOT_KINDS = [
    ("full_desired", 1.10, 0, 30),
    ("moderate_constraint", 0.55, 0, 30),
    ("tight_constraint", 0.18, 0, 30),
    ("adaptive_midcycle", 0.35, None, 15),   # legacy construction: Ca back-derived from allowance
    ("essential_shortfall", -0.10, 0, 30),
]
# Midcycle experiment: initial plan = moderate-budget GA allocation; after ELAPSED_DAYS the actual
# spend exceeds the planned spend by each overrun fraction (explicit, exogenous scenario parameter).
OVERRUN_LEVELS = (0.0, 0.05, 0.10, 0.15, 0.20)
ELAPSED_DAYS = 15

SCOPE_NOTE = ("Implemented pilot uses one electrical method per activity (one gene per activity). "
              "The general formulation allows household-accepted alternative methods; method "
              "substitution is not tested here. Inputs are synthetic assumptions, not observed data.")


# ================================================================ input validation
def _num(row, key, ctx, allow_blank=False):
    raw = (row.get(key) or "").strip()
    if raw == "":
        if allow_blank:
            return None
        raise ValueError(f"{ctx}: missing value for '{key}'")
    try:
        v = float(raw)
    except ValueError:
        raise ValueError(f"{ctx}: '{key}' is not numeric ({raw!r})")
    if not math.isfinite(v):
        raise ValueError(f"{ctx}: '{key}' is not finite")
    return v


def _on_grid(v):
    return abs(v * 2 - round(v * 2)) < 1e-9


def parse_activity(row):
    """Validate one activity_methods row. Returns activity dict, or None for an excluded cycle load."""
    ctx = f"{row.get('household_id')}/{row.get('activity_id')}"
    watts_raw = (row.get("assumed_avg_watts") or "").strip()
    L = _num(row, "essential_min_hours_day", ctx)
    T = _num(row, "desired_hours_day", ctx)
    H = _num(row, "max_method_hours_day", ctx)
    if watts_raw == "":
        if L != 0 or T != 0 or H != 0:
            raise ValueError(f"{ctx}: blank watts but non-zero hours; excluded cycle loads must have 0/0/0")
        return None
    W = _num(row, "assumed_avg_watts", ctx)
    if W <= 0:
        raise ValueError(f"{ctx}: watts must be > 0")
    if not (0 <= L <= T):
        raise ValueError(f"{ctx}: need 0 <= L <= T (L={L}, T={T})")
    if T <= 0:
        raise ValueError(f"{ctx}: desired hours T must be > 0")
    if T > H:
        raise ValueError(f"{ctx}: desired hours {T} exceed method availability {H}")
    if not (_on_grid(L) and _on_grid(T)):
        raise ValueError(f"{ctx}: L and T must be multiples of 0.5 h")
    return dict(id=row["activity_id"], watts=W, minimum=int(round(L * 2)), target=int(round(T * 2)),
                availability=int(math.floor(H * 2 + 1e-9)))


def validate_scenario(ctx, budget, incurred, days, rate, billing_days):
    if not (isinstance(days, int) and 1 <= days <= billing_days):
        raise ValueError(f"{ctx}: remaining days must be an integer in [1, {billing_days}] (got {days})")
    if not (math.isfinite(rate) and rate > 0):
        raise ValueError(f"{ctx}: electricity rate must be finite and > 0 (got {rate})")
    if not (math.isfinite(budget) and budget >= 0):
        raise ValueError(f"{ctx}: budget must be finite and >= 0")
    if not (math.isfinite(incurred) and incurred >= 0):
        raise ValueError(f"{ctx}: incurred cost must be finite and >= 0")


def load_inputs(log):
    with (INPUT / "households.csv").open(newline="", encoding="utf-8") as f:
        households = list(csv.DictReader(f))
    with (INPUT / "activity_methods.csv").open(newline="", encoding="utf-8") as f:
        method_rows = list(csv.DictReader(f))
    profiles = []
    seen_h = set()
    for h in households:
        hid = h["household_id"]
        if hid in seen_h:
            raise ValueError(f"duplicate household id {hid}")
        seen_h.add(hid)
        billing = _num(h, "billing_days", hid)
        if billing != int(billing) or billing < 1:
            raise ValueError(f"{hid}: billing_days must be a positive integer")
        rate = _num(h, "assumed_effective_php_per_kwh", hid)
        fixed = _num(h, "fixed_energy_kwh_per_day", hid)
        if rate <= 0:
            raise ValueError(f"{hid}: electricity rate must be > 0")
        if fixed < 0:
            raise ValueError(f"{hid}: fixed energy must be >= 0")
        acts, excluded = [], []
        for r in method_rows:
            if r["household_id"] != hid:
                continue
            a = parse_activity(r)
            if a is None:
                excluded.append(r["activity_id"])
            else:
                acts.append(a)
        if len({a["id"] for a in acts}) != len(acts):
            raise ValueError(f"{hid}: duplicate activity ids")
        if not acts:
            raise ValueError(f"{hid}: no adjustable activities")
        profiles.append(dict(id=hid, name=h["profile"], fixed=fixed, rate=rate, billing_days=int(billing),
                             activities=acts, excluded=excluded))
        log.append(("input_validation", "PASS",
                    f"{hid}: {len(acts)} activities validated (0<=L<=T<=H, half-hour grid, watts>0); "
                    f"rate={rate}>0; billing_days={int(billing)}; excluded cycle loads={excluded or 'none'}"))
    known = {p["id"] for p in profiles}
    orphans = {r["household_id"] for r in method_rows} - known
    if orphans:
        raise ValueError(f"activity rows reference unknown households: {sorted(orphans)}")
    return profiles


def selftest_validation(log):
    """Confirm the validators actually reject bad input."""
    base = dict(household_id="T", activity_id="a", assumed_avg_watts="50",
                essential_min_hours_day="2", desired_hours_day="4", max_method_hours_day="8")
    bad_rows = {
        "T > availability": dict(base, desired_hours_day="9"),
        "L > T": dict(base, essential_min_hours_day="5"),
        "T = 0 with watts": dict(base, essential_min_hours_day="0", desired_hours_day="0"),
        "watts <= 0": dict(base, assumed_avg_watts="0"),
        "off half-hour grid": dict(base, desired_hours_day="4.25"),
        "negative L": dict(base, essential_min_hours_day="-1"),
        "non-numeric": dict(base, desired_hours_day="abc"),
        "blank watts with hours": dict(base, assumed_avg_watts=""),
    }
    ok = True
    for name, row in bad_rows.items():
        try:
            parse_activity(row)
            ok = False
            log.append(("validator_selftest", "FAIL", f"accepted bad activity: {name}"))
        except ValueError:
            pass
    bad_sc = {
        "D = 0": (100, 0, 0, 12, 30), "D > billing days": (100, 0, 31, 12, 30),
        "rate = 0": (100, 0, 10, 0, 30), "rate < 0": (100, 0, 10, -1, 30),
        "rate NaN": (100, 0, 10, float("nan"), 30), "negative budget": (-1, 0, 10, 12, 30),
        "negative incurred": (100, -5, 10, 12, 30), "non-integer D": (100, 0, 10.5, 12, 30),
    }
    for name, (b, c, d, r, bd) in bad_sc.items():
        try:
            validate_scenario("selftest", b, c, d, r, bd)
            ok = False
            log.append(("validator_selftest", "FAIL", f"accepted bad scenario: {name}"))
        except ValueError:
            pass
    if parse_activity(dict(base, assumed_avg_watts="", essential_min_hours_day="0",
                           desired_hours_day="0", max_method_hours_day="0")) is not None:
        ok = False
    log.append(("validator_selftest", "PASS" if ok else "FAIL",
                f"{len(bad_rows)} invalid activity rows and {len(bad_sc)} invalid scenarios rejected"))
    return ok


# ================================================================ model (locked formulation)
def energy(p, x):                       # E(x), kWh/day
    return p["fixed"] + sum(a["watts"] * k * 0.5 / 1000 for a, k in zip(p["activities"], x))


def hafi(p, x):                         # V(x)
    return sum(k / a["target"] for a, k in zip(p["activities"], x)) / len(x)


def minimum(p):
    return [a["minimum"] for a in p["activities"]]


def desired(p):
    return [a["target"] for a in p["activities"]]


def hafi_floor(p):                      # V at essentials only (reporting reference; objective unchanged)
    return hafi(p, minimum(p))


def gain_over_floor(p, v):              # reporting-only affine rescaling of V (does not change ordering)
    fl = hafi_floor(p)
    return (v - fl) / (1 - fl) if fl < 1 else 1.0


def essential_protected(p, x):          # computed from the allocation, never hard-coded
    return all(k >= a["minimum"] for a, k in zip(p["activities"], x))


def within_bounds(p, x):                # L_i <= A_i <= T_i and A_i <= availability H_i
    return all(a["minimum"] <= k <= a["target"] and k <= a["availability"]
               for a, k in zip(p["activities"], x))


def allowance(budget, incurred, days, rate):
    return (budget - incurred) / (days * rate)


def projected_cost(p, x, incurred, days):   # C(x) = Ca + D*R*E(x)
    return incurred + days * p["rate"] * energy(p, x)


def fitness(p, x):                      # lexicographic tuple; both parts rounded to remove float-noise ties
    return (round(hafi(p, x), FITNESS_DECIMALS), round(-energy(p, x), FITNESS_DECIMALS))


def repair(p, x, allow):
    """Clip to [L,T]; remove optional half-hours with lowest HAFI gained per kWh until affordable."""
    x = [max(a["minimum"], min(a["target"], int(k))) for a, k in zip(p["activities"], x)]
    while energy(p, x) > allow + TOL:
        choices = [i for i, a in enumerate(p["activities"]) if x[i] > a["minimum"]]
        if not choices:
            return None
        i = max(choices, key=lambda i: p["activities"][i]["watts"] * p["activities"][i]["target"])
        x[i] -= 1
    return x


def ga_run(p, allow, seed):
    """Same GA as the pilot (RNG call order preserved). Also records initial-population best and
    the first generation at which the final fitness was reached."""
    if energy(p, minimum(p)) > allow + TOL:
        return None
    rng = random.Random(seed)
    pop = []
    for _ in range(POP_SIZE):
        x = [rng.randint(a["minimum"], a["target"]) for a in p["activities"]]
        pop.append(repair(p, x, allow))
    pop[0] = minimum(p)                 # essential seed
    fit = lambda x: fitness(p, x)
    hist = []
    for _ in range(GENERATIONS):
        pop.sort(key=fit, reverse=True)
        hist.append(fit(pop[0]))
        new = pop[:ELITES]
        while len(new) < POP_SIZE:
            a = max(rng.sample(pop, TOURNAMENT), key=fit)
            b = max(rng.sample(pop, TOURNAMENT), key=fit)
            child = [a[i] if rng.random() < 0.5 else b[i] for i in range(len(a))]
            for i in range(len(child)):
                if rng.random() < MUT_P:
                    child[i] += rng.choice(MUT_STEPS)
            fixed = repair(p, child, allow)
            new.append(fixed if fixed is not None else minimum(p))
        pop = new
    best = max(pop, key=fit)
    hist.append(fit(best))
    final = fit(best)
    return dict(best=best,
                init_hafi=hist[0][0],
                first_gen=next(i for i, h in enumerate(hist) if h == final))


# ================================================================ scenarios
def build_pilot_scenarios(profiles):
    scenarios = []
    for p in profiles:
        em, ed = energy(p, minimum(p)), energy(p, desired(p))
        assert ed > em
        for kind, frac, incurred, days in PILOT_KINDS:
            if kind == "adaptive_midcycle":
                total_budget = round(30 * p["rate"] * (em + 0.55 * (ed - em)), 2)
                incurred = round(total_budget - 15 * p["rate"] * (em + frac * (ed - em)), 2)
                construction = "legacy: Ca back-derived from target allowance; does not test continuation"
            else:
                total_budget = round(days * p["rate"] * (em + frac * (ed - em)), 2)
                construction = "B = round(D*R*(Emin + f*delta), 2)"
            validate_scenario(p["id"] + "_" + kind, total_budget, incurred, days, p["rate"], p["billing_days"])
            allow = allowance(total_budget, incurred, days, p["rate"])
            scenarios.append(dict(
                scenario_id=p["id"] + "_" + kind, household=p["id"], type=kind, budget_php=total_budget,
                incurred_php=incurred, remaining_days=days, rate_php_per_kwh=p["rate"],
                allowance_kwh_day=round(allow, 5), essential_kwh_day=round(em, 5),
                desired_kwh_day=round(ed, 5),
                shortfall_php=round(max(0, incurred + days * p["rate"] * em - total_budget), 2),
                status="ESSENTIAL_SHORTFALL" if allow < em - 1e-8 else "FEASIBLE",
                hafi_floor=round(hafi_floor(p), 5), construction=construction))
    return scenarios


# ================================================================ experiments
def run_pilot(profiles, scenarios):
    P = {p["id"]: p for p in profiles}
    runs, plans = [], {}
    for s in scenarios:
        if s["status"] != "FEASIBLE":
            continue
        p = P[s["household"]]
        allow = allowance(s["budget_php"], s["incurred_php"], s["remaining_days"], s["rate_php_per_kwh"])
        rep = repair(p, desired(p), allow)
        rep_hafi = hafi(p, rep)
        for seed in SEEDS:
            res = ga_run(p, allow, seed)
            x = res["best"]
            assert x is not None and within_bounds(p, x) and energy(p, x) <= allow + TOL
            plans[(s["scenario_id"], seed)] = x
            v = hafi(p, x)
            cost = projected_cost(p, x, s["incurred_php"], s["remaining_days"])
            runs.append(dict(
                scenario_id=s["scenario_id"], seed=seed, hafi=round(v, 6),
                daily_kwh=round(energy(p, x), 6), projected_total_php=round(cost, 2),
                budget_php=s["budget_php"], essential_protected=essential_protected(p, x),
                allocation_half_hours=json.dumps(x),
                init_best_hafi=round(res["init_hafi"], 6), repair_only_hafi=round(rep_hafi, 6),
                hafi_floor=round(hafi_floor(p), 6), hafi_gain_over_floor=round(gain_over_floor(p, v), 6),
                allowance_kwh_day=round(allow, 6), energy_slack_kwh=round(allow - energy(p, x), 6),
                within_budget=cost <= s["budget_php"] + 1e-9,
                first_gen_at_final=res["first_gen"], init_equals_final=res["init_hafi"] == round(v, FITNESS_DECIMALS)))
    return runs, plans


def summarize_pilot(scenarios, runs, profiles):
    P = {p["id"]: p for p in profiles}
    out = []
    for s in scenarios:
        sub = [r for r in runs if r["scenario_id"] == s["scenario_id"]]
        row = dict(scenario_id=s["scenario_id"], status=s["status"], shortfall_php=s["shortfall_php"],
                   hafi_floor=s["hafi_floor"])
        if sub:
            p = P[s["household"]]
            allow = allowance(s["budget_php"], s["incurred_php"], s["remaining_days"], s["rate_php_per_kwh"])
            rep = hafi(p, repair(p, desired(p), allow))
            m = lambda k: statistics.mean(r[k] for r in sub)
            row.update(
                mean_hafi=round(m("hafi"), 5), min_hafi=round(min(r["hafi"] for r in sub), 5),
                max_hafi=round(max(r["hafi"] for r in sub), 5), runs=len(sub),
                mean_hafi_gain_over_floor=round(m("hafi_gain_over_floor"), 5),
                mean_init_best_hafi=round(m("init_best_hafi"), 5),
                min_init_best_hafi=round(min(r["init_best_hafi"] for r in sub), 5),
                repair_only_hafi=round(rep, 5),
                runs_init_equals_final=sum(r["init_equals_final"] for r in sub),
                median_first_gen_at_final=statistics.median(r["first_gen_at_final"] for r in sub),
                max_first_gen_at_final=max(r["first_gen_at_final"] for r in sub),
                distinct_allocations=len({r["allocation_half_hours"] for r in sub}),
                distinct_daily_kwh=len({r["daily_kwh"] for r in sub}),
                all_essential_protected=all(r["essential_protected"] for r in sub),
                all_within_budget=all(r["within_budget"] for r in sub))
        else:
            row.update(runs=0)
        out.append(row)
    return out


def run_midcycle(profiles, plans):
    """Continue-vs-recalculate. Initial plan = the moderate-budget GA allocation for the same seed."""
    P = {p["id"]: p for p in profiles}
    scen, runs = [], []
    for p in profiles:
        mod_id = p["id"] + "_moderate_constraint"
        em = energy(p, minimum(p))
        ed = energy(p, desired(p))
        B = round(30 * p["rate"] * (em + 0.55 * (ed - em)), 2)
        for o in OVERRUN_LEVELS:
            sid = f"{p['id']}_midcycle_overrun{int(round(o * 100)):02d}"
            n_short = 0
            for seed in SEEDS:
                x_old = plans[(mod_id, seed)]
                e_old = energy(p, x_old)
                planned = ELAPSED_DAYS * p["rate"] * e_old
                Ca = round((1 + o) * planned, 2)
                D = 30 - ELAPSED_DAYS
                validate_scenario(sid, B, Ca, D, p["rate"], p["billing_days"])
                allow = allowance(B, Ca, D, p["rate"])
                short = round(max(0, Ca + D * p["rate"] * em - B), 2)
                feasible = allow >= em - 1e-8
                cont_cost = projected_cost(p, x_old, Ca, D)
                row = dict(
                    scenario_id=sid, household=p["id"], overrun_fraction=o, seed=seed,
                    budget_php=B, planned_half_cycle_spend_php=round(planned, 2), incurred_php=Ca,
                    remaining_days=D, remaining_budget_php=round(B - Ca, 2),
                    allowance_kwh_day=round(allow, 6), essential_kwh_day=round(em, 6),
                    status="FEASIBLE" if feasible else "ESSENTIAL_SHORTFALL", shortfall_php=short,
                    hafi_floor=round(hafi_floor(p), 6),
                    initial_plan_half_hours=json.dumps(x_old), initial_plan_hafi=round(hafi(p, x_old), 6),
                    initial_plan_kwh=round(e_old, 6),
                    continue_projected_total_php=round(cont_cost, 2),
                    continue_budget_overrun_php=round(max(0, cont_cost - B), 2),
                    continue_within_budget=cont_cost <= B + 1e-9, continue_hafi=round(hafi(p, x_old), 6))
                blank = dict(recalc_half_hours="", recalc_hafi="", recalc_kwh="", recalc_projected_total_php="",
                             recalc_within_budget="", recalc_essential_protected="",
                             hafi_change_recalc_minus_continue="", recalc_first_gen_at_final="")
                if feasible:
                    res = ga_run(p, allow, MID_SEED_OFFSET + seed)
                    x_new = res["best"]
                    assert within_bounds(p, x_new) and energy(p, x_new) <= allow + TOL
                    c_new = projected_cost(p, x_new, Ca, D)
                    row.update(
                        recalc_half_hours=json.dumps(x_new), recalc_hafi=round(hafi(p, x_new), 6),
                        recalc_kwh=round(energy(p, x_new), 6), recalc_projected_total_php=round(c_new, 2),
                        recalc_within_budget=c_new <= B + 1e-9,
                        recalc_essential_protected=essential_protected(p, x_new),
                        hafi_change_recalc_minus_continue=round(hafi(p, x_new) - hafi(p, x_old), 6),
                        recalc_first_gen_at_final=res["first_gen"])
                else:
                    row.update(blank)
                    n_short += 1
                runs.append(row)
            scen.append(sid)
    return runs


def summarize_midcycle(runs):
    out = []
    for sid in dict.fromkeys(r["scenario_id"] for r in runs):
        sub = [r for r in runs if r["scenario_id"] == sid]
        feas = [r for r in sub if r["status"] == "FEASIBLE"]
        row = dict(scenario_id=sid, household=sub[0]["household"], overrun_fraction=sub[0]["overrun_fraction"],
                   runs=len(sub), status=sub[0]["status"] if len({r["status"] for r in sub}) == 1 else "MIXED",
                   budget_php=sub[0]["budget_php"],
                   mean_incurred_php=round(statistics.mean(r["incurred_php"] for r in sub), 2),
                   mean_allowance_kwh_day=round(statistics.mean(r["allowance_kwh_day"] for r in sub), 5),
                   essential_kwh_day=sub[0]["essential_kwh_day"],
                   mean_shortfall_php=round(statistics.mean(r["shortfall_php"] for r in sub), 2),
                   mean_initial_plan_hafi=round(statistics.mean(r["initial_plan_hafi"] for r in sub), 5),
                   continue_within_budget_runs=sum(r["continue_within_budget"] for r in sub),
                   mean_continue_projected_total_php=round(statistics.mean(r["continue_projected_total_php"] for r in sub), 2),
                   mean_continue_budget_overrun_php=round(statistics.mean(r["continue_budget_overrun_php"] for r in sub), 2),
                   hafi_floor=sub[0]["hafi_floor"], recalc_runs=len(feas))
        if feas:
            row.update(
                mean_recalc_hafi=round(statistics.mean(r["recalc_hafi"] for r in feas), 5),
                min_recalc_hafi=round(min(r["recalc_hafi"] for r in feas), 5),
                max_recalc_hafi=round(max(r["recalc_hafi"] for r in feas), 5),
                mean_recalc_projected_total_php=round(statistics.mean(r["recalc_projected_total_php"] for r in feas), 2),
                recalc_within_budget_runs=sum(r["recalc_within_budget"] for r in feas),
                recalc_essential_protected_runs=sum(r["recalc_essential_protected"] for r in feas),
                mean_hafi_change=round(statistics.mean(r["hafi_change_recalc_minus_continue"] for r in feas), 5))
        out.append(row)
    return out


# ================================================================ independent verification
def verify_outputs(log):
    """Recompute every recorded row from the raw input CSVs and the recorded allocation only
    (does not call the GA, repair, or any model function above)."""
    with (INPUT / "households.csv").open(newline="") as f:
        H = {r["household_id"]: r for r in csv.DictReader(f)}
    A = {}
    with (INPUT / "activity_methods.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            if r["assumed_avg_watts"].strip():
                A.setdefault(r["household_id"], []).append(
                    (float(r["assumed_avg_watts"]), float(r["essential_min_hours_day"]) * 2,
                     float(r["desired_hours_day"]) * 2, float(r["max_method_hours_day"]) * 2))

    def calc(hid, x):
        fx = float(H[hid]["fixed_energy_kwh_per_day"])
        e = fx + sum(w * k / 2 / 1000 for (w, L, T, Hh), k in zip(A[hid], x))
        v = sum(k / T for (w, L, T, Hh), k in zip(A[hid], x)) / len(x)
        ok = all(L - 1e-9 <= k <= T + 1e-9 and k <= Hh + 1e-9 for (w, L, T, Hh), k in zip(A[hid], x))
        ess = all(k >= L - 1e-9 for (w, L, T, Hh), k in zip(A[hid], x))
        fl = sum(L / T for (w, L, T, Hh) in A[hid]) / len(A[hid])
        return e, v, ok, ess, fl

    def rd(name):
        with (OUT / name).open(newline="") as f:
            return list(csv.DictReader(f))

    sc = {s["scenario_id"]: s for s in rd("scenarios.csv")}
    runs = rd("ga_independent_runs.csv")
    bad = dict(values=0, bounds=0, budget=0, essential=0, order=0, repair=0)
    for r in runs:
        s = sc[r["scenario_id"]]
        hid = s["household"]
        x = json.loads(r["allocation_half_hours"])
        e, v, ok, ess, fl = calc(hid, x)
        cost = float(s["incurred_php"]) + int(s["remaining_days"]) * float(s["rate_php_per_kwh"]) * e
        if (abs(v - float(r["hafi"])) > 1e-6 or abs(e - float(r["daily_kwh"])) > 1e-6
                or abs(cost - float(r["projected_total_php"])) > 0.006 or abs(fl - float(r["hafi_floor"])) > 1e-6):
            bad["values"] += 1
        bad["bounds"] += not ok
        bad["budget"] += cost > float(s["budget_php"]) + 1e-9
        bad["essential"] += (ess != (r["essential_protected"] == "True")) or not ess
        bad["order"] += not (fl - 1e-9 <= float(r["init_best_hafi"]) <= float(r["hafi"]) + 1e-9)
        bad["repair"] += float(r["repair_only_hafi"]) > float(r["hafi"]) + 1e-9
    pairs = {(r["scenario_id"], r["seed"]) for r in runs}
    feas_n = sum(1 for s in sc.values() if s["status"] == "FEASIBLE")
    log.append(("pilot_run_count", "PASS" if len(runs) == len(pairs) == feas_n * len(SEEDS) else "FAIL",
                f"{len(runs)} rows, {len(pairs)} unique scenario-seed pairs, expected {feas_n * len(SEEDS)}"))
    log.append(("pilot_values_recomputed", "PASS" if bad["values"] == 0 else "FAIL",
                f"HAFI, kWh, projected cost and floor recomputed independently; mismatches={bad['values']}"))
    log.append(("pilot_bounds_availability", "PASS" if bad["bounds"] == 0 else "FAIL",
                f"L<=A<=T and A<=H; violations={bad['bounds']}"))
    log.append(("pilot_budget", "PASS" if bad["budget"] == 0 else "FAIL", f"projected cost <= budget; violations={bad['budget']}"))
    log.append(("pilot_essential_protection", "PASS" if bad["essential"] == 0 else "FAIL",
                f"computed from allocations; violations or flag mismatches={bad['essential']}"))
    log.append(("pilot_floor_init_final_order", "PASS" if bad["order"] == 0 else "FAIL",
                f"floor <= initial-population best <= final HAFI; violations={bad['order']}"))
    log.append(("pilot_final_vs_repair_only", "PASS" if bad["repair"] == 0 else "INFO",
                f"final HAFI >= repair-only HAFI in all rows (rows below={bad['repair']}); heuristic, not guaranteed"))
    short_ids = [i for i, s in sc.items() if s["status"] != "FEASIBLE"]
    log.append(("pilot_shortfall_not_run", "PASS" if not any(r["scenario_id"] in short_ids for r in runs) else "FAIL",
                f"no GA rows for shortfall scenarios {short_ids}"))
    # shortfall recomputation
    badsf = 0
    for s in sc.values():
        hid = s["household"]
        emin = float(H[hid]["fixed_energy_kwh_per_day"]) + sum(w * L / 2 / 1000 for (w, L, T, Hh) in A[hid])
        sf = max(0, float(s["incurred_php"]) + int(s["remaining_days"]) * float(s["rate_php_per_kwh"]) * emin - float(s["budget_php"]))
        badsf += abs(sf - float(s["shortfall_php"])) > 0.006
        badsf += (sf > 1e-6) != (s["status"] != "FEASIBLE") and not (0 < sf < 0.006)
    log.append(("pilot_shortfall_formula", "PASS" if badsf == 0 else "FAIL", f"Cmin - B recomputed for 15 scenarios; mismatches={badsf}"))

    mid = rd("midcycle_runs.csv")
    bm = dict(cont=0, recalc=0, ess=0, status=0, ctrl=0, plan=0)
    for r in mid:
        hid = r["household"]
        B, Ca, D = float(r["budget_php"]), float(r["incurred_php"]), int(r["remaining_days"])
        R = float(H[hid]["assumed_effective_php_per_kwh"])
        x0 = json.loads(r["initial_plan_half_hours"])
        e0, v0, ok0, ess0, fl = calc(hid, x0)
        bm["plan"] += not (ok0 and ess0)
        bm["cont"] += abs(Ca + D * R * e0 - float(r["continue_projected_total_php"])) > 0.006
        emin = float(H[hid]["fixed_energy_kwh_per_day"]) + sum(w * L / 2 / 1000 for (w, L, T, Hh) in A[hid])
        feas = (B - Ca) / (D * R) >= emin - 1e-8
        bm["status"] += feas != (r["status"] == "FEASIBLE")
        if float(r["overrun_fraction"]) == 0.0:
            bm["ctrl"] += not (r["continue_within_budget"] == "True")
        if feas:
            x1 = json.loads(r["recalc_half_hours"])
            e1, v1, ok1, ess1, _ = calc(hid, x1)
            c1 = Ca + D * R * e1
            bm["recalc"] += (not ok1) or c1 > B + 1e-9 or abs(v1 - float(r["recalc_hafi"])) > 1e-6 or abs(c1 - float(r["recalc_projected_total_php"])) > 0.006
            bm["ess"] += not ess1
    log.append(("midcycle_initial_plan_valid", "PASS" if bm["plan"] == 0 else "FAIL", f"{len(mid)} rows; invalid initial plans={bm['plan']}"))
    log.append(("midcycle_continue_cost", "PASS" if bm["cont"] == 0 else "FAIL", f"continue-plan cost recomputed; mismatches={bm['cont']}"))
    log.append(("midcycle_status_rule", "PASS" if bm["status"] == 0 else "FAIL", f"feasible/shortfall status recomputed; mismatches={bm['status']}"))
    log.append(("midcycle_recalc_valid", "PASS" if bm["recalc"] == 0 else "FAIL", f"recalculated plans within bounds/budget with matching values; failures={bm['recalc']}"))
    log.append(("midcycle_essential_protection", "PASS" if bm["ess"] == 0 else "FAIL", f"recalculated plans below an essential minimum={bm['ess']}"))
    log.append(("midcycle_zero_overrun_control", "PASS" if bm["ctrl"] == 0 else "FAIL", f"0% overrun: continuing the plan stays within budget; failures={bm['ctrl']}"))
    return all(l[1] != "FAIL" for l in log)


def compare_with_original(runs, scenarios, profiles):
    """Compare v2 pilot results with the preserved original pilot (read-only)."""
    p_runs, p_scen = ORIG / "ga_independent_runs.csv", ORIG / "scenarios.csv"
    if not (p_runs.exists() and p_scen.exists()):
        return []
    with p_runs.open(newline="") as f:
        orig = list(csv.DictReader(f))
    with p_scen.open(newline="") as f:
        oscen = {s["scenario_id"]: s for s in csv.DictReader(f)}
    omap = {(r["scenario_id"], r["seed"]): r for r in orig}
    rows = []
    for s in scenarios:
        sid = s["scenario_id"]
        o = oscen[sid]
        same_scen = all(str(o[k]) == str(s[k]) for k in
                        ("budget_php", "incurred_php", "remaining_days", "allowance_kwh_day",
                         "essential_kwh_day", "desired_kwh_day", "shortfall_php", "status"))
        sub = [r for r in runs if r["scenario_id"] == sid]
        same_h = same_a = 0
        for r in sub:
            orow = omap.get((sid, str(r["seed"])))
            if orow:
                same_h += abs(float(orow["hafi"]) - r["hafi"]) < 1e-9
                same_a += orow["allocation_half_hours"] == r["allocation_half_hours"]
        rows.append(dict(
            scenario_id=sid, scenario_definition_identical=same_scen, v2_runs=len(sub),
            seeds_identical_final_hafi=same_h, seeds_identical_allocation=same_a,
            original_mean_hafi=round(statistics.mean(float(omap[(sid, str(r['seed']))]['hafi']) for r in sub), 5) if sub else "",
            v2_mean_hafi=round(statistics.mean(r["hafi"] for r in sub), 5) if sub else ""))
    return rows


# ================================================================ output helpers
def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        h.update(f.read())
    return h.hexdigest()


def write_csv(path, records, fields=None):
    if not records:
        return
    fields = fields or list(dict.fromkeys(k for r in records for k in r))
    with Path(path).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, restval="")
        w.writeheader()
        w.writerows(records)


def main():
    OUT.mkdir(exist_ok=True)
    log = []
    ok = selftest_validation(log)
    profiles = load_inputs(log)
    scenarios = build_pilot_scenarios(profiles)
    log.append(("scenario_validation", "PASS", f"{len(scenarios)} pilot scenarios validated (days integer in range, rate>0, budget/incurred>=0)"))
    runs, plans = run_pilot(profiles, scenarios)
    mid = run_midcycle(profiles, plans)
    write_csv(OUT / "scenarios.csv", scenarios)
    write_csv(OUT / "ga_independent_runs.csv", runs)
    write_csv(OUT / "ga_summary.csv", summarize_pilot(scenarios, runs, profiles))
    write_csv(OUT / "midcycle_runs.csv", mid)
    write_csv(OUT / "midcycle_summary.csv", summarize_midcycle(mid))
    cmp_rows = compare_with_original(runs, scenarios, profiles)
    write_csv(OUT / "comparison_with_original_pilot.csv", cmp_rows)
    verified = verify_outputs(log)
    write_csv(OUT / "validation_log.csv", [dict(check=a, result=b, detail=c) for a, b, c in log])
    manifest = dict(
        project="KuryenTipid v2", scope_note=SCOPE_NOTE,
        python_version=sys.version, implementation=platform.python_implementation(), platform=platform.platform(),
        script_sha256=sha256(__file__),
        input_sha256={p.name: sha256(p) for p in sorted(INPUT.glob("*.csv"))},
        ga_parameters=dict(population=POP_SIZE, generations=GENERATIONS, tournament=TOURNAMENT, elites=ELITES,
                           mutation_probability=MUT_P, mutation_steps=list(MUT_STEPS), crossover="uniform",
                           fitness="lexicographic (HAFI, -energy), both rounded to %d decimals" % FITNESS_DECIMALS,
                           seeds=[SEEDS[0], SEEDS[-1]], midcycle_recalc_seed_offset=MID_SEED_OFFSET),
        midcycle_design=dict(initial_plan="moderate-budget GA allocation, same seed", elapsed_days=ELAPSED_DAYS,
                             remaining_days=30 - ELAPSED_DAYS, overrun_fractions=list(OVERRUN_LEVELS),
                             note="overrun = actual spend / planned spend - 1 over the elapsed days; exogenous scenario parameter"),
        budget_factors={k: f for k, f, _, _ in PILOT_KINDS},
        output_sha256={p.name: sha256(p) for p in sorted(OUT.glob("*.csv"))},
        all_checks_passed=bool(ok and verified),
        generated_utc=datetime.now(timezone.utc).isoformat(timespec="seconds") + " (only non-deterministic field)")
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for a, b, c in log:
        print(f"[{b}] {a}: {c}")
    print("ALL CHECKS PASSED" if manifest["all_checks_passed"] else "CHECKS FAILED")
    return 0 if manifest["all_checks_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
