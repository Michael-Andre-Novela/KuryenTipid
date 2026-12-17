"""Supplementary budget sweep; execute from repository root, or pass --root.
Independent method enumeration is used solely as an exact reference.
"""
import argparse
import copy
import csv
import hashlib
import itertools
import json
import platform
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as F
from pathlib import Path

from kuryentipid_v3.model import parse_scenario
from kuryentipid_v3.search import run_search, SearchSettings
from kuryentipid_v3.verify import verify_allocation

FACTORS = tuple(map(F, ("-0.10", "0", "0.10", "0.18", "0.25", "0.40", "0.55", "0.70", "0.85", "1.00", "1.10")))
BASE = {"H01":"h01-moderate-none", "H02":"h02-moderate-loose-extended", "H03":"h03-moderate-loose-extended"}
LEVELS = {F("0.18"):"tight", F("0.55"):"moderate", F("1.10"):"full_desired"}
SEEDS = range(30)

def read(path):
    return json.loads(path.read_text())

def dump(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

def units(h):
    n = F(h)*2
    assert n.denominator == 1
    return int(n)

def enumerate_methods(raw):
    """Direct independent method duration enumeration, no decoder calls."""
    activities = sorted(raw["activities"], key=lambda a:a["activity_id"])
    targets = tuple(units(a["desired_hours"]) for a in activities)
    minimum = tuple(units(a["essential_hours"]) for a in activities)
    caps = {a["appliance_id"]:a["quantity"]*units(a["available_hours_per_unit"])-units(a["reserved_device_hours"]) for a in raw["appliances"]}
    options = []
    for act, low, high in zip(activities, minimum, targets):
        methods = [m for m in raw["methods"] if m["approved"] and m["activity_id"]==act["activity_id"]]
        opts = []
        for split in itertools.product(*(range(min(high,units(m["max_hours_day"]))+1) for m in methods)):
            if low <= sum(split) <= high:
                opts.append((sum(split), [(m["appliance_id"],n) for m,n in zip(methods,split)], sum(F(m["average_watts"])*n/2000 for m,n in zip(methods,split))))
        options.append(opts)
    cheapest = {}
    matrices = 0
    fixed = F(raw["fixed_energy_kwh_day"])+F(raw["committed_energy_kwh_day"])
    for matrix in itertools.product(*options):
        matrices += 1
        remaining = caps.copy()
        for _,uses,_ in matrix:
            for device,n in uses:
                remaining[device]-=n
        if min(remaining.values())<0: continue
        total = tuple(row[0] for row in matrix)
        energy = fixed+sum(row[2] for row in matrix)
        if total not in cheapest or energy<cheapest[total]: cheapest[total]=energy
    assert minimum in cheapest and targets in cheapest
    return cheapest, minimum, targets, matrices

def exact_for(raw, data):
    cheapest, minimum, targets, matrices = data
    rate, days, spent, budget = F(raw["rate_php_per_kwh"]),raw["remaining_days"], F(raw["incurred_php"]), F(raw["budget_php"])
    cost=lambda e:spent+days*rate*e
    eligible = [(sum(F(n,t) for n,t in zip(total,targets))/len(targets),-e) for total,e in cheapest.items() if cost(e)<=budget]
    best=max(eligible,default=None)
    return {"minimum_energy":str(cheapest[minimum]),"minimum_cost":str(cost(cheapest[minimum])),
            "shortfall":str(max(F(0),cost(cheapest[minimum])-budget)),
            "exact_hafi":str(best[0]) if best else None,"exact_energy":str(-best[1]) if best else None,
            "exact_cost":str(cost(-best[1])) if best else None,"matrices":matrices,
            "physical_vectors":len(cheapest),"affordable_vectors":len(eligible)}

def manifest(root):
    core=read(root/"inputs/v3/core_manifest.json")["scenarios"]
    with (root/"original_pilot/scenarios.csv").open() as stream:
        original={r["household"]:r for r in csv.DictReader(stream) if r["type"]=="full_desired"}
    archived={r["scenario_id"]:r["reference"]["optimum_fitness"] for r in map(json.loads,(root/"v3_results/core/references.jsonl").read_text().splitlines())}
    cases=[]
    for profile,key in BASE.items():
        data=enumerate_methods(core[key])
        orig=original[profile]
        emin,edes=F(orig["essential_kwh_day"]),F(orig["desired_kwh_day"])
        previous=None
        for a in FACTORS:
            raw=copy.deepcopy(core[key])
            b=round(360*(emin+a*(edes-emin)),2)
            raw.update(scenario_id=f"{profile.lower()}-budget-{int(a*100):+d}".replace("+","p").replace("--","-m"),budget_php=f"{float(b):.2f}",interval_minutes=30)
            ref=exact_for(raw,data)
            assert F(ref["minimum_energy"])==emin
            if a in LEVELS:
                archive_key=key.replace("moderate",LEVELS[a])
                assert F(core[archive_key]["budget_php"])==b
                value=tuple(F(x["numerator"],x["denominator"]) for x in archived[archive_key])
                assert (F(ref["exact_hafi"]),-F(ref["exact_energy"]))==value
            if ref["exact_hafi"] is not None:
                now=F(ref["exact_hafi"])
                assert previous is None or previous<=now
                previous=now
            assert (ref["exact_hafi"] is None)==(a<0)
            if a>=1: assert F(ref["exact_hafi"])==1
            cases.append({"profile":profile,"factor":f"{float(a):.2f}","baseline":key,"input":raw,"reference":ref})
    return cases

def job(pair):
    case, seed = pair
    raw,ref=case["input"],case["reference"]
    s=parse_scenario(raw)
    result=run_search(s,seed=seed)
    row={"case":raw["scenario_id"],"profile":case["profile"],"factor":case["factor"],"seed":seed,"scenario_sha256":s.fingerprint,
         "status":result.status,"seconds":result.work.elapsed_seconds,"proposals":result.work.search.attempted if hasattr(result.work,"search") else len(result.proposals),
         "minimum_cost":str(result.precheck.minimum_cost_php),"shortfall":str(result.precheck.shortfall_php)}
    assert F(row["minimum_cost"])==F(ref["minimum_cost"])
    if ref["exact_hafi"] is None:
        assert result.status=="ESSENTIAL_SHORTFALL" and result.final_best is None and not result.proposals
        assert F(row["shortfall"])==F(ref["shortfall"])
        return row
    assert result.status=="FEASIBLE" and result.validated and result.final_best is not None and len(result.proposals)==4800
    f=result.final_best
    totals=dict(zip(result.activity_order,f.units))
    alloc=dict(f.decoded.allocation_units)
    m=verify_allocation(s,totals,alloc)
    assert m.within_budget and (m.hafi,-m.total_energy_kwh)==f.fitness
    ref_fit=(F(ref["exact_hafi"]),-F(ref["exact_energy"]))
    assert f.fitness<=ref_fit
    row.update(hafi=str(m.hafi),energy=str(m.total_energy_kwh),cost=str(m.projected_cost_php),totals=totals,allocation=alloc,exact=f.fitness==ref_fit,proposals=len(result.proposals))
    return row

def verify(root, output):
    cases=manifest(root)
    assert read(output/"cases.json")==cases
    byid={c["input"]["scenario_id"]:c for c in cases}
    rows=[json.loads(line) for line in (output/"runs.jsonl").read_text().splitlines()]
    assert len(rows)==len(cases)*len(SEEDS)
    assert {(r["case"],r["seed"]) for r in rows}==set(itertools.product(byid,SEEDS))
    summary=[]
    for case in cases:
        raw,ref=case["input"],case["reference"]
        s=parse_scenario(raw)
        rr=[r for r in rows if r["case"]==raw["scenario_id"]]
        feasible=[]
        for r in rr:
            assert r["scenario_sha256"]==s.fingerprint
            assert F(r["minimum_cost"])==F(ref["minimum_cost"])
            if ref["exact_hafi"] is None:
                assert r["status"]=="ESSENTIAL_SHORTFALL" and r["proposals"]==0 and F(r["shortfall"])==F(ref["shortfall"])
            else:
                assert r["status"]=="FEASIBLE" and r["proposals"]==4800
                m=verify_allocation(s,r["totals"],r["allocation"])
                assert m.within_budget and (m.hafi,m.total_energy_kwh,m.projected_cost_php)==(F(r["hafi"]),F(r["energy"]),F(r["cost"]))
                obj=(m.hafi,-m.total_energy_kwh); best=(F(ref["exact_hafi"]),-F(ref["exact_energy"]))
                assert obj<=best and r["exact"]==(obj==best)
                feasible.append(r)
        summary.append({"profile":case["profile"],"factor":case["factor"],"budget":raw["budget_php"],**ref,
                        "attempted":len(rr),"ga_runs":len(feasible),"exact_matches":sum(r["exact"] for r in feasible),
                        "mean_hafi":str(sum(F(r["hafi"]) for r in feasible)/len(feasible)) if feasible else None,
                        "mean_seconds":statistics.mean(r["seconds"] for r in feasible) if feasible else None})
    return summary

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path.cwd())
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--workers",type=int,default=4)
    p.add_argument("--verify",action="store_true")
    a=p.parse_args()
    if a.verify:
        summary=verify(a.root,a.output)
        assert summary==read(a.output/"summary.json")
        print("PASS",len(summary),sum(r["attempted"] for r in summary),sum(r["ga_runs"] for r in summary),sum(r["exact_matches"] for r in summary))
        return
    a.output.mkdir(parents=True,exist_ok=False)
    cases=manifest(a.root)
    dump(a.output/"cases.json",cases)
    paths=[a.root/"inputs/v3/core_manifest.json",a.root/"original_pilot/scenarios.csv",a.root/"v3_results/core/references.jsonl",*sorted((a.root/"kuryentipid_v3").glob("*.py")),Path(__file__)]
    dump(a.output/"provenance.json",{"python":sys.version,"platform":platform.platform(),"workers":a.workers,"settings":vars(SearchSettings())|{"mutation_probability":"9/50"},"sha256":{str(p.relative_to(a.root) if p.is_relative_to(a.root) else p.name):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}})
    with ProcessPoolExecutor(max_workers=a.workers) as pool, (a.output/"runs.jsonl").open("w") as stream:
        jobs=[(case,seed) for case in cases for seed in SEEDS]
        for i,row in enumerate(pool.map(job,jobs),1):
            stream.write(json.dumps(row,sort_keys=True)+"\n")
            if i%30==0: stream.flush(); print(i,"/",len(jobs),row["case"],flush=True)
    summary=verify(a.root,a.output)
    dump(a.output/"summary.json",summary)
    print("PASS",len(summary),sum(r["attempted"] for r in summary),sum(r["ga_runs"] for r in summary),sum(r["exact_matches"] for r in summary))
if __name__=="__main__": main()
