"""Read-only check of the interval-general V3 mathematical formulation.

Direct tiny method-matrix enumeration is independent of the decoder.
Archived optimal witnesses are checked for arithmetic and feasibility; this
script does not re-enumerate all archived optima or rerun the GA experiments.
Run from the repository root with python -m tools.verify_v3_math_formulation.
"""
from collections import defaultdict
from fractions import Fraction as F
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

from kuryentipid_v3.decoder import decode, precheck
from kuryentipid_v3.model import ValidationError, parse_scenario
from kuryentipid_v3.search import run_search


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def exact(v):
    return F(v["numerator"], v["denominator"]) if isinstance(v, dict) else F(v)


def counts(hours, delta):
    value = F(hours)/delta
    require(value.denominator == 1, "off-grid independent input")
    return int(value)


def independent(raw, minutes, allocation):
    """Return all formula metrics or None for a physical constraint violation."""
    delta = F(minutes, 60)
    acts = sorted(raw.get("activities", []), key=lambda a: a["activity_id"])
    methods = raw.get("methods", [])
    caps = {d["appliance_id"]: counts(d["quantity"]*F(d["available_hours_per_unit"])-F(d["reserved_device_hours"]), delta)
            for d in raw.get("appliances", [])}
    require(set(allocation) == {m["method_id"] for m in methods}, "method coverage")
    totals = {a["activity_id"]:0 for a in acts}
    use = dict.fromkeys(caps, 0)
    adjustable = F(0)
    for m in methods:
        y = allocation[m["method_id"]]
        cap = counts(m["max_hours_day"], delta) if m["approved"] else 0
        if type(y) is not int or not 0 <= y <= cap:
            return None
        totals[m["activity_id"]] += y
        use[m["appliance_id"]] += y
        adjustable += F(m["average_watts"])*delta*y/1000
    if any(use[k] > caps[k] for k in caps):
        return None
    if any(not F(a["essential_hours"]) <= delta*totals[a["activity_id"]] <= F(a["desired_hours"]) for a in acts):
        return None
    total_energy = F(raw.get("fixed_energy_kwh_day", "0")) + F(raw.get("committed_energy_kwh_day", "0")) + adjustable
    hafi = (sum((delta*totals[a["activity_id"]]/F(a["desired_hours"]) for a in acts), F(0))/len(acts)) if acts else None
    floor = (sum((F(a["essential_hours"])/F(a["desired_hours"]) for a in acts),F(0))/len(acts)) if acts else None
    days = raw["remaining_days"]
    cost = F(raw["incurred_php"]) + days*F(raw["rate_php_per_kwh"])*total_energy if days else None
    return {"totals":totals,"energy":total_energy,"adjustable":adjustable,"hafi":hafi,
            "floor":floor,"cost":cost,"within_budget":cost<=F(raw["budget_php"]) if cost is not None else None,
            "use":use}


def assert_decode(raw, minutes, s, z, d):
    require(d.status == "FEASIBLE", f"{s.scenario_id}: decode failed {d.status}")
    m = independent(raw, minutes, dict(d.allocation_units))
    require(m is not None and m["totals"] == z, f"{s.scenario_id}: invalid allocation witness")
    require((m["energy"],m["adjustable"],m["hafi"],m["floor"],m["cost"],m["within_budget"],m["use"]) ==
            (d.total_energy_kwh,d.adjustable_energy_kwh,d.hafi,d.hafi_floor,d.projected_cost_php,d.within_budget,dict(d.appliance_units)),
            f"{s.scenario_id}: formula/decoder mismatch")
    return m


def fixture():
    return {"schema_version":"kuryentipid.v3.input/1","scenario_id":"math-formulation-fixture",
            "provenance":"Synthetic mathematical correctness fixture, not household data.",
            "budget_php":"54","incurred_php":"0","remaining_days":30,"rate_php_per_kwh":"12",
            "activities":[{"activity_id":i,"essential_hours":"0.5","desired_hours":"1"} for i in ("a","b")],
            "appliances":[{"appliance_id":k,"quantity":1,"available_hours_per_unit":"1",
                           "reserved_device_hours":"0","physical_unit_ids":[k+"-1"]} for k in ("cheap","alt")],
            "methods":[{"method_id":i+"-"+k,"activity_id":i,"appliance_id":k,"approved":True,
                        "max_hours_day":"1","average_watts":w}
                       for i,k,w in (("a","cheap","60"),("a","alt","120"),("b","cheap","60"),("b","alt","180"))]}


def tiny_cases():
    out = []
    for label in ("base","exact_essential_budget","one_cent_below","physical_shortage",
                  "fixed_committed_reserved","unapproved","zero_watt"):
        r = fixture()
        r["scenario_id"] += "-"+label
        if label == "exact_essential_budget": r["budget_php"]="21.60"
        elif label == "one_cent_below": r["budget_php"]="21.59"
        elif label == "physical_shortage":
            r["appliances"][0]["available_hours_per_unit"]="0.5"
            r["appliances"][1]["available_hours_per_unit"]="0"
            r["incurred_php"]="100"  # physical failure must take precedence
        elif label == "fixed_committed_reserved":
            r.update(fixed_energy_kwh_day="0.1",committed_energy_kwh_day="0.05",incurred_php="3",remaining_days=10,budget_php="40")
            r["appliances"][0].update(quantity=2,available_hours_per_unit="0.5",reserved_device_hours="0.5",
                                       physical_unit_ids=["cheap-1","cheap-2"])
        elif label == "unapproved":
            r["methods"][1]["approved"]=False
        elif label == "zero_watt":
            r["methods"][0]["average_watts"]="0"
            r["methods"][2]["average_watts"]="0"
            r["appliances"][0]["available_hours_per_unit"]="1.5"
            r["budget_php"]="0"
        out.append((label,r))
    return out


def check_tiny(raw, minutes):
    s = parse_scenario(dict(raw,interval_minutes=minutes))
    delta = F(minutes,60)
    acts = s.activities
    ids = [a.activity_id for a in acts]
    methods = raw["methods"]
    bounds = [range(counts(m["max_hours_day"],delta)+1 if m["approved"] else 1) for m in methods]
    matrices = 0
    by_vector = {}
    objectives = []
    for y in product(*bounds):
        matrices += 1
        m = independent(raw, minutes, dict(zip([m["method_id"] for m in methods],y)))
        if m is None: continue
        z = tuple(m["totals"][i] for i in ids)
        by_vector[z] = min(by_vector.get(z,m["energy"]),m["energy"])
        if m["within_budget"]:
            objectives.append((m["hafi"],-m["energy"]))
    essential = tuple(a.essential_units for a in acts)
    p = precheck(s)
    if essential not in by_vector:
        require(not by_vector and p.status=="AGGREGATE_PHYSICAL_INFEASIBLE" and p.shortfall_php is None,"essential physical theorem")
        cert = p.decode_result.certificate
        require(cert.delivered_units == cert.cut_capacity_units < cert.requested_units,"minimum cut witness")
    else:
        minimum = min(by_vector.values())
        require(by_vector[essential]==minimum==p.minimum_energy_kwh,"essential minimum energy theorem")
        cost = F(raw["incurred_php"])+raw["remaining_days"]*F(raw["rate_php_per_kwh"])*minimum
        require(cost==p.minimum_cost_php and max(F(0),cost-F(raw["budget_php"]))==p.shortfall_php,"shortfall formula")
        require((p.status=="FEASIBLE")==bool(objectives),"essential financial theorem")
    affordable = []
    vectors = 0
    for z in product(*(range(a.essential_units,a.target_units+1) for a in acts)):
        vectors += 1
        d = decode(s,dict(zip(ids,z)))
        if z not in by_vector:
            require(d.status=="AGGREGATE_PHYSICAL_INFEASIBLE","direct enumeration/physical decoder mismatch")
            continue
        m=assert_decode(raw,minutes,s,dict(zip(ids,z)),d)
        require(m["energy"]==by_vector[z],"conditional energy optimum mismatch")
        if m["within_budget"]: affordable.append((m["hafi"],-m["energy"]))
    best_method=max(objectives,default=None)
    best_totals=max(affordable,default=None)
    require(best_method==best_totals,"representation optimum equivalence")
    return {"matrices":matrices,"vectors":vectors,"precheck":p.status,
            "best_fitness":[str(x) for x in best_totals] if best_totals else None}


def check_boundaries():
    checks = []
    for interval in (30,15):
        raw = fixture()
        raw.update(interval_minutes=interval,remaining_days=0,incurred_php="55")
        raw.pop("rate_php_per_kwh")
        p=precheck(parse_scenario(raw))
        require(p.status=="COMPLETED_CYCLE" and p.completed_overrun_php==1 and p.daily_allowance_kwh is None,"completed cycle")
        checks.append(f"{interval}: completed-cycle/no division")
        raw=fixture()
        raw.update(interval_minutes=interval,activities=[],appliances=[],methods=[],fixed_energy_kwh_day="0.1",committed_energy_kwh_day="0.05")
        p=precheck(parse_scenario(raw))
        require(p.status=="BASELINE_ONLY_FEASIBLE" and p.minimum_cost_php==54 and p.hafi_floor is None,"baseline-only")
        raw["budget_php"]="53.99"
        p=precheck(parse_scenario(raw))
        require(p.status=="BASELINE_ONLY_SHORTFALL" and p.shortfall_php==F(".01"),"baseline-only shortfall")
        checks.append(f"{interval}: baseline-only equality and shortfall")
        raw=fixture()
        raw.update(interval_minutes=interval,budget_php="0")
        raw["incurred_php"]="1"
        p=precheck(parse_scenario(raw))
        require(p.daily_allowance_kwh==-F(1,360) and p.status=="ESSENTIAL_SHORTFALL","negative allowance")
        checks.append(f"{interval}: exhausted-budget negative allowance")
        raw=fixture()
        raw["interval_minutes"]=interval
        raw["activities"][0]["essential_hours"]="0.1"
        try:
            parse_scenario(raw)
        except ValidationError:
            checks.append(f"{interval}: off-grid rejection")
        else:
            raise ValueError("off-grid not rejected")
        raw=fixture()
        raw["interval_minutes"]=interval
        for a in raw["activities"]: a["desired_hours"]=a["essential_hours"]
        run=run_search(parse_scenario(raw),seed=0)
        require(run.status=="FEASIBLE" and run.validated and run.skipped_reason=="NO_DISCRETIONARY_DEMAND" and not run.proposals,"no discretionary demand")
        checks.append(f"{interval}: no optional duration, no evolution")
    return checks


def check_archives(root):
    cases=json.loads((root/"inputs/v3/core_manifest.json").read_text())["scenarios"]
    core=list(map(json.loads,(root/"v3_results/core/references.jsonl").read_text().splitlines()))
    require({r["scenario_id"] for r in core}==set(cases) and len(core)==len(cases),"core coverage")
    scaled=0
    for row in core:
        raw=cases[row["scenario_id"]]
        ref=row["reference"]
        s=parse_scenario(raw)
        require(s.fingerprint==row["scenario_sha256"],"core fingerprint")
        y=dict(ref["allocation_units"])
        m=independent(raw,30,y)
        require(m is not None and m["within_budget"] and [m["hafi"],-m["energy"]]==list(map(exact,ref["optimum_fitness"])),"core archived fitness witness")
        require(tuple(m["totals"][a.activity_id] for a in s.activities)==tuple(ref["best_units"]),"core archived vector witness")
        p=precheck(s)
        require(p.minimum_energy_kwh==exact(ref["precheck"]["minimum_energy_kwh"]) and p.minimum_cost_php==exact(ref["precheck"]["minimum_cost_php"]),"core essential reference")
        fine=independent(raw,15,{k:2*v for k,v in y.items()})
        require(fine is not None and (fine["energy"],fine["hafi"],fine["cost"])==(m["energy"],m["hafi"],m["cost"]),"half-hour witness embedding")
        finer=parse_scenario(dict(raw,interval_minutes=15))
        q=precheck(finer)
        require((q.status,q.minimum_energy_kwh,q.minimum_cost_php)==(p.status,p.minimum_energy_kwh,p.minimum_cost_php),"core essential grid invariance")
        d=decode(finer,fine["totals"])
        f=assert_decode(raw,15,finer,fine["totals"],d)
        require(f["energy"]==fine["energy"],"fixed half-hour optimal totals inconsistent on fine grid")
        scaled+=1
    interval_rows=list(map(json.loads,(root/"v3_results/interval_sensitivity/results.jsonl").read_text().splitlines()))
    paired=defaultdict(dict)
    archived_ga=0
    for r in interval_rows:
        raw=cases[r["case"]]
        minutes=r["interval_minutes"]
        s=parse_scenario(dict(raw,interval_minutes=minutes))
        require(s.fingerprint==r["scenario_sha256"],"interval fingerprint")
        z={k:counts(v,F(minutes,60)) for k,v in r["activity_hours"].items()}
        m=assert_decode(raw,minutes,s,z,decode(s,z))
        fit=(F(r["exact_hafi"]),-F(r["exact_energy_kwh_day"]))
        require((m["hafi"],-m["energy"])==fit and m["cost"]==F(r["exact_projected_cost_php"]) and m["within_budget"],"interval archive reference totals")
        paired[r["case"]][minutes]=fit
        for a in r["runs"]:
            energy=F(a["energy_kwh_day"])
            cost=F(raw["incurred_php"])+raw["remaining_days"]*F(raw["rate_php_per_kwh"])*energy
            objective=(F(a["hafi"]),-energy)
            require(cost==F(a["projected_cost_php"])<=F(raw["budget_php"]) and objective<=fit and a["exact"]==(objective==fit),"interval GA archived scalar arithmetic")
            archived_ga+=1
    require(len(paired)==8 and all(set(v)=={15,30} and v[15]>=v[30] for v in paired.values()),"interval nesting")
    return {"core_reference_allocation_witnesses":len(core),"core_reference_witnesses_embedded_in_15_min_grid":scaled,
            "core_essential_prechecks_both_intervals":2*len(core),"interval_reference_vectors_redecoded":len(interval_rows),
            "interval_pairs_nonworsening":len(paired),"interval_ga_archived_scalar_records":archived_ga}


def main():
    root=Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd()
    results={}
    for label,raw in tiny_cases():
        results[label]={str(minutes):check_tiny(raw,minutes) for minutes in (30,15)}
        a,b=results[label]["30"]["best_fitness"],results[label]["15"]["best_fitness"]
        require(a is None or (b is not None and tuple(map(F,b))>=tuple(map(F,a))),"fixture fine grid nesting")
    paths=["inputs/v3/core_manifest.json","v3_results/core/references.jsonl","v3_results/interval_sensitivity/results.jsonl",
           *[str(p.relative_to(root)) for p in sorted((root/"kuryentipid_v3").glob("*.py"))]]
    print(json.dumps({"status":"PASS","tiny_fixture_interval_combinations":sum(len(v) for v in results.values()),
           "tiny_matrices_checked":sum(t["matrices"] for v in results.values() for t in v.values()),
           "tiny_total_vectors_checked":sum(t["vectors"] for v in results.values() for t in v.values()),
           "tiny_results":results,"boundary_checks":check_boundaries(),"archive_checks":check_archives(root),
           "input_and_engine_sha256":{p:sha256((root/p).read_bytes()).hexdigest() for p in paths}},
          indent=2,sort_keys=True))

if __name__=="__main__": main()
