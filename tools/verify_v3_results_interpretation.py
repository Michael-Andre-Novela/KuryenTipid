"""Reaggregate published V3 evidence for the Step 5 manuscript (read only).

Run from the integrated repository root:
    python -m tools.verify_v3_results_interpretation
Optional --repo and --budget-root are useful when reviewing a patch separately.
No GA reruns, reference enumeration, or archived file edits are performed.
"""
import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction as F
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean, median


def check(condition, label):
    if not condition:
        raise AssertionError(label)


def q(x):
    return F(x["numerator"], x["denominator"]) if isinstance(x, dict) else F(x)


def load(path):
    return json.loads(path.read_text())


def lines(path):
    op = gzip.open if path.suffix == ".gz" else open
    with op(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def fitness(row, prefix=""):
    return q(row[prefix+"hafi"]), -q(row[prefix+"energy_kwh_day"])


def allocation(raw, units, interval=30):
    """Independent arithmetic for stored reference and budget-sweep witnesses."""
    d = F(interval, 60)
    caps = {a["appliance_id"]: q(a["available_hours_per_unit"])*a["quantity"]-q(a["reserved_device_hours"])
            for a in raw["appliances"]}
    acts = {a["activity_id"]: a for a in raw["activities"]}
    methods = {m["method_id"]: m for m in raw["methods"]}
    check(set(units)==set(methods), "allocation IDs")
    used, service = defaultdict(F), defaultdict(F)
    energy = q(raw.get("fixed_energy_kwh_day",0))+q(raw.get("committed_energy_kwh_day",0))
    for mid, v in units.items():
        m = methods[mid]
        hours = d*v
        check(type(v) is int and 0<=hours<=q(m["max_hours_day"]) and (m["approved"] or v==0), "method cap")
        used[m["appliance_id"]]+=hours
        service[m["activity_id"]]+=hours
        energy+=q(m["average_watts"])*hours/1000
    check(all(used[k]<=c for k,c in caps.items()), "resource capacity")
    check(all(q(a["essential_hours"])<=service[k]<=q(a["desired_hours"]) for k,a in acts.items()), "essential and target bounds")
    hafi = sum(service[k]/q(a["desired_hours"]) for k,a in acts.items())/len(acts)
    cost = q(raw["incurred_php"])+raw["remaining_days"]*q(raw["rate_php_per_kwh"])*energy
    return hafi, energy, cost, dict(service)


def core(root):
    c = root/"v3_results/core"
    manifest = load(root/"inputs/v3/core_manifest.json")
    scenarios = manifest["scenarios"]
    artifact = load(c/"artifact_manifest.json")["files"]
    for filename, meta in artifact.items():
        p = c/filename
        check(p.stat().st_size==meta["bytes"] and digest(p)==meta["sha256"], filename)
    references = {}
    ref_details = {}
    essential = {}
    for row in lines(c/"references.jsonl"):
        sid = row["scenario_id"]
        ref = row["reference"]
        check(ref["status"]=="COMPLETE" and sid not in references, "complete unique references")
        objective = tuple(map(q,ref["optimum_fitness"]))
        v,e,cost,totals = allocation(scenarios[sid],dict(ref["allocation_units"]))
        check((v,-e)==objective and cost<=q(scenarios[sid]["budget_php"]), "reference witness")
        check(ref["precheck"]["status"]=="FEASIBLE", "core essential feasibility")
        references[sid]=objective
        essential[sid]=q(ref["precheck"]["minimum_cost_php"])
        ref_details[sid]={"hafi":str(v),"energy":str(e),"cost":str(cost),"hours":{k:str(x) for k,x in sorted(totals.items())}}
    check(len(references)==27 and set(references)==set(scenarios),"reference coverage")
    a = rows(c/"actual_runs.csv")
    check(len(a)==1620 and len({r["run_id"] for r in a})==1620,"actual runs")
    by_key = {(r["scenario_id"],r["arm"],int(r["seed"])): r for r in a}
    check(len(by_key)==1620,"unique seed pairs")
    check(set(by_key)=={(sid,arm,s) for sid in scenarios for arm in ("ga","random") for s in range(30)},"core full matrix")
    matches = Counter()
    pair_outcomes = Counter()
    initial_exact = improved = improved_exact = improved_hafi = init_improved_repair = 0
    equal_energy_only = 0
    initially_suboptimal_no_gain = 0
    misses = Counter()
    repair_only = {}
    per_arm = defaultdict(list)
    for r in a:
        sid, arm = r["scenario_id"],r["arm"]
        target=references[sid]
        fit=fitness(r)
        check(r["status"]=="FEASIBLE" and r["validated"]=="true","verified actual plan")
        check((q(r["reference_hafi"]),-q(r["reference_energy_kwh_day"]))==target,"reference link")
        check(fit<=target and (fit==target)==(r["exact_optimum"]=="true"),"lexicographic attainment")
        raw=scenarios[sid]
        cost=q(raw["incurred_php"])+raw["remaining_days"]*q(raw["rate_php_per_kwh"])*(-fit[1])
        check(cost==q(r["projected_cost_php"]) and cost<=q(raw["budget_php"]) and q(r["hafi_floor"])<=fit[0]<=1,"core scalar cost/fulfillment")
        check(int(r["proposal_count"])==4800 and int(r["decoder_calls"])==int(r["cache_misses"])+1,"proposal/decoder accounting")
        matches[arm]+=fit==target
        per_arm[arm].append(r)
        if arm=="ga":
            seed=int(r["seed"])
            other=by_key[sid,"random",seed]
            init=fitness(r,"initial_")
            rep=fitness(r,"repair_only_")
            check(fitness(other,"initial_")==init and r["initial_records_sha256"]==other["initial_records_sha256"],"matched initialization")
            check(rep<=init<=fit and fit<=target,"stage progression")
            check(sid not in repair_only or repair_only[sid]==rep,"deterministic repair")
            repair_only[sid]=rep
            initial_exact+=init==target
            init_improved_repair+=init>rep
            improved+=fit>init
            improved_hafi+=fit[0]>init[0]
            equal_energy_only+=(fit>init and fit[0]==init[0])
            improved_exact+=(fit>init and fit==target)
            initially_suboptimal_no_gain+=(init<target and fit==init)
            otherfit=fitness(other)
            pair_outcomes["tie" if fit==otherfit else "ga_win" if fit>otherfit else "control_win"]+=1
            if fit!=target:
                misses[(sid,str(100*(target[0]-fit[0])),str(fit[1]-target[1]))]+=1
    logical=rows(c/"logical_runs.csv")
    check(len(logical)==1800,"logical run denominator")
    # Use the manifest cell-to-scenario relationships rather than treating reuse as new observations.
    cell_map={r["cell_id"]:r for r in manifest["cells"]}
    check(len(cell_map)==30 and len({r["case_id"] for r in cell_map.values()})==15,"matched design")
    pairs=rows(c/"paired_runs.csv")
    check(len(pairs)==900 and sum(r["is_new_pair"]=="true" for r in pairs)==810,"logical vs new pairs")
    check(all(r["pair_valid"]=="true" for r in pairs),"valid pairs")
    effects=Counter()
    effect_rows=[]
    by_case=defaultdict(dict)
    for cell in cell_map.values():
        by_case[cell["case_id"]][cell["model"]]=cell["scenario_id"]
    for case, ids in sorted(by_case.items()):
        r,x=references[ids["restricted"]],references[ids["extended"]]
        check(x>=r,"adding approvals cannot worsen optimum")
        effects["hafi_gain" if x[0]>r[0] else "energy_saving_equal_hafi" if x[1]>r[1] else "tie"]+=1
        check(essential[ids["restricted"]]==essential[ids["extended"]],"essential costs unchanged")
        effect_rows.append({"case":case,"hafi_gain_pp":str(100*(x[0]-r[0])),
                            "equal_hafi_energy_saving_kwh":str(x[1]-r[1]) if x[0]==r[0] else None})
    work={}
    keys=["initial_physical_deletions","initial_budget_deletions","initial_zero_saving_deletions",
          "search_physical_deletions","search_budget_deletions","search_zero_saving_deletions"]
    for arm, rr in per_arm.items():
        times=[float(r["time_seconds"]) for r in rr]
        work[arm]={"mean_decoder_calls":round(mean(int(r["decoder_calls"]) for r in rr),6),
                   "mean_repair_deletions":round(mean(sum(int(r[k]) for k in keys) for r in rr),6),
                   "mean_seconds":round(mean(times),9),"median_seconds":round(median(times),9),
                   "max_seconds":round(max(times),9),"target_misses":sum(r["target_miss"]=="true" for r in rr)}
    return {"manifest_files_verified":len(artifact),"actual_runs":len(a),"logical_runs":len(logical),
            "unique_scenarios":len(references),"logical_cases":len(by_case),"logical_pairs":len(pairs),
            "reused_labels":len(logical)-len(a),"reference_witnesses_checked":len(ref_details),
            "archived_method_matrix_count":load(c/"method_check.json")["method_matrices_before_shared_caps"],
            "archived_allocation_checks":load(c/"verification.json")["checks"]["allocations_checked"],
            "matches":dict(matches),"pair_outcomes":dict(pair_outcomes),
            "repair_only_exact_scenarios":sum(rep==references[sid] for sid,rep in repair_only.items()),
            "initial_exact_pairs":initial_exact,"initial_improved_repair_pairs":init_improved_repair,"ga_improved":improved,"ga_hafi_improved":improved_hafi,
            "ga_energy_only_improved":equal_energy_only,"ga_improved_to_exact":improved_exact,
            "ga_initially_suboptimal_unchanged":initially_suboptimal_no_gain,
            "ga_misses":[{"scenario":k[0],"hafi_gap_pp":k[1],"energy_gap_kwh":k[2],"seeds":v} for k,v in sorted(misses.items())],
            "model_effects":dict(effects),"model_effect_rows":effect_rows,
            "essential_projected_cost_by_profile":{p:str(next(v for sid,v in essential.items() if sid.startswith(p.lower()))) for p in ("H01","H02","H03")},
            "h03_moderate_witnesses":{sid:v for sid,v in ref_details.items() if sid.startswith("h03-moderate")},
            "work_actual_only":work},references


def sequential(root):
    s=root/"v3_results/sequential"
    prov=load(s/"provenance.json")
    for filename,sha in prov["output_sha256"].items():
        check(digest(s/filename)==sha,"sequential hash "+filename)
    for filename,sha in prov["input_sha256"].items():
        check(digest(root/filename)==sha,"sequential input hash "+filename)
    design=load(s/"design.json")
    ledger=lines(s/"trajectories.jsonl.gz")
    check(len(ledger)==279 and len({tuple(r[k] for k in ("profile","path","policy","seed")) for r in ledger})==279,"trajectory keys")
    check([r for r in ledger if r["profile"]=="catalog"]==load(s/"catalog_trajectories.json"),"catalog subset")
    groups=defaultdict(Counter)
    recoveries=Counter()
    shortfalls=defaultdict(set)
    day20_examples=[]
    catalog={}
    optimizer_ids=set()
    for r in ledger:
        raw=design["inputs"][r["profile"]]
        budget=q(raw["budget_php"]); spent=F(0); service=F(0); days=0
        for step in r["ledger"]:
            day=step["day"]; rate=q(step["rate"])
            spent+=q(step["unexpected_expense"])
            check(q(step["incurred"])==spent and day==days,"accrued ledger")
            if "optimizer_id" in step: optimizer_ids.add(step["optimizer_id"])
            if "plan" not in step:
                check(step["diagnostic"]["status"]=="ESSENTIAL_SHORTFALL","stop diagnosis")
                check(q(step["diagnostic"]["shortfall_php"])>0,"positive stopped shortfall")
                if r["profile"]!="catalog" and r["policy"]=="repeated" and r["path"]=="expense" and day==20:
                    shortfalls[r["profile"]].add(str(q(step["diagnostic"]["shortfall_php"])))
                break
            dec=step["plan"]["decoded"]
            v,e,_,_=allocation(raw,dict(dec["allocation_units"]))
            check(v==q(dec["hafi"]) and e==q(dec["total_energy_kwh"]),"sequential plan arithmetic")
            projected=spent+(30-day)*rate*e
            check(projected==q(step["projected_cost"]) and (projected>budget)==step["projected_breach"],"projection")
            if step["prior_plan"]:
                prior=step["prior_plan"]["decoded"]
                continuation=spent+(30-day)*rate*q(prior["total_energy_kwh"])
                check(continuation==q(step["continuation_cost"]),"continuation comparison")
                check((continuation>budget>=projected)==step["immediate_recovery"],"recovery")
                if r["profile"]!="catalog" and r["policy"]=="repeated" and step["immediate_recovery"]:
                    recoveries[(day,r["path"])]+=1
                if r["profile"]=="H02" and r["path"]=="rate" and r["policy"]=="repeated" and day==20:
                    day20_examples.append((str(100*(v-q(prior["hafi"]))),str(projected-continuation),
                                          str(100*q(step["plan_change"]["activity"])),str(100*q(step["plan_change"]["method"]))))
            check(q(step["daily_charge"])==rate*e,"day charge")
            spent+=10*rate*e; service+=10*v; days+=10
        check(days==r["completed_days"] and spent==q(r["accrued_cost"]),"terminal ledger")
        check(q(r["mean_hafi"])==service/days,"observed HAFI")
        category="complete_over_budget" if days==30 and spent>budget else "complete_within_budget" if days==30 else "stopped_shortfall"
        check(r["terminal_breach"]==(spent>budget if days==30 else None),"terminal breach")
        if r["profile"]=="catalog":
            catalog[r["path"]+"/"+r["policy"]]={"category":category,"cost":str(spent)}
        else:
            groups[r["policy"]][category]+=1
    check(len(optimizer_ids)==load(s/"summary.json")["optimizer_calls"],"optimizer reuse")
    outages=load(s/"outages.json")
    check(len(outages)==20 and all(x["diagnostic"]["status"]=="AGGREGATE_PHYSICAL_INFEASIBLE" and not x["old_plan_executable"] for x in outages),"outage diagnostics")
    check(len(day20_examples)==10 and len(set(day20_examples))==1,"H02 day-20 example")
    return {"trajectories":len(ledger),"core_trajectories":270,"catalog_trajectories":9,"optimizer_calls":len(optimizer_ids),
            "policies":{p:{k:counts[k] for k in ("complete_within_budget","complete_over_budget","stopped_shortfall")} for p,counts in sorted(groups.items())},
            "repeated_immediate_recoveries":{f"day{day}_{path}":v for (day,path),v in sorted(recoveries.items())},
            "day20_repeated_expense_shortfalls":{k:sorted(v) for k,v in sorted(shortfalls.items())},
            "h02_day20_rate_example":dict(zip(("hafi_gain_pp","cost_delta_php","activity_change_percent","method_change_percent"),day20_examples[0])),
            "catalog":catalog,"outage_records":len(outages),"distinct_outage_states":len({x["input_sha256"] for x in outages}),
            "historical_execution_revision_recorded":prov["run_source_commit"] is not None}


def interval(root, references):
    data=lines(root/"v3_results/interval_sensitivity/results.jsonl")
    scenarios=load(root/"inputs/v3/core_manifest.json")["scenarios"]
    check(len(data)==16,"16 interval rows")
    counts=Counter(); by_case=defaultdict(dict)
    for r in data:
        sid,grid=r["case"],r["interval_minutes"]
        ref=q(r["exact_hafi"]),-q(r["exact_energy_kwh_day"])
        if grid==30: check(ref==references[sid],"coarse exact references")
        check(len(r["runs"])==10 and {x["seed"] for x in r["runs"]}==set(range(10)),"interval seeds")
        check(q(r["exact_projected_cost_php"])==-360*ref[1]<=q(scenarios[sid]["budget_php"]),"interval exact cost and affordability")
        for run in r["runs"]:
            fit=q(run["hafi"]),-q(run["energy_kwh_day"])
            check(fit<=ref and run["exact"]==(fit==ref) and run["proposals"]==4800,"interval match")
            check(q(run["projected_cost_php"])==-360*fit[1]<=q(scenarios[sid]["budget_php"]),"interval run cost and affordability")
            counts[grid]+=run["exact"]
        by_case[sid][grid]=r
    comparisons=[]
    for sid,grid in sorted(by_case.items()):
        a,b=grid[30],grid[15]
        gain=q(b["exact_hafi"])-q(a["exact_hafi"])
        cost=q(b["exact_projected_cost_php"])-q(a["exact_projected_cost_php"])
        check((q(b["exact_hafi"]),-q(b["exact_energy_kwh_day"]))>=(q(a["exact_hafi"]),-q(a["exact_energy_kwh_day"])),"grid nesting")
        changes={k:str(q(b["activity_hours"][k])-q(v)) for k,v in a["activity_hours"].items() if q(b["activity_hours"][k])!=q(v)}
        comparisons.append({"case":sid,"hafi_gain_pp":str(100*gain),"cost_delta_php":str(cost),"hour_changes":changes,
                            "matches_30":sum(x["exact"] for x in a["runs"]),"matches_15":sum(x["exact"] for x in b["runs"])})
    return {"cases":len(by_case),"ga_calls":160,"exact_matches_by_grid":dict(counts),"comparisons":comparisons}


def budget_sweep(directory):
    cases=load(directory/"cases.json")
    arr=lines(directory/"runs.jsonl")
    sums=load(directory/"summary.json")
    by_case={x["input"]["scenario_id"]:x for x in cases}
    summary={(x["profile"],x["factor"]):x for x in sums}
    check(len(cases)==len(sums)==33 and len(arr)==990,"budget matrix")
    counts=Counter(); groups=defaultdict(list)
    for r in arr:
        x=by_case[r["case"]]; raw=x["input"]; ref=x["reference"]
        check(r["profile"]==x["profile"] and r["factor"]==x["factor"],"budget case identity")
        groups[r["case"]].append(r["seed"])
        counts[r["status"]]+=1
        if r["status"]=="ESSENTIAL_SHORTFALL":
            check(r["proposals"]==0 and q(r["shortfall"])==q(ref["minimum_cost"])-q(raw["budget_php"])>0,"sweep shortfall")
        else:
            check(r["status"]=="FEASIBLE" and r["proposals"]==4800,"sweep feasible call")
            v,e,cost,_=allocation(raw,r["allocation"])
            check((v,e,cost)==tuple(q(r[k]) for k in ("hafi","energy","cost")),"sweep final arithmetic")
            check((v,e)==(q(ref["exact_hafi"]),q(ref["exact_energy"])) and cost<=q(raw["budget_php"]) and r["exact"],"sweep objective")
    check(all(sorted(s)==list(range(30)) for s in groups.values()) and len(groups)==33,"sweep seeds")
    for case in cases:
        ref=case["reference"]; raw=case["input"]
        sm=summary[case["profile"],case["factor"]]
        check(all(sm[k]==ref[k] for k in ("minimum_cost","minimum_energy","shortfall","exact_cost","exact_energy","exact_hafi","matrices","physical_vectors","affordable_vectors")),"sweep case/summary agreement")
        check(q(sm["budget"])==q(raw["budget_php"]) and sm["attempted"]==30,"sweep summary inputs")
        feasible=ref["exact_hafi"] is not None
        check(sm["ga_runs"]==sm["exact_matches"]==(30 if feasible else 0),"sweep summary counts")
    shortfalls={}; floors={}; first_full={}
    for p in ("H01","H02","H03"):
        profile=sorted((x for x in sums if x["profile"]==p),key=lambda x:q(x["factor"]))
        previous=F(0)
        for x in profile:
            if x["exact_hafi"] is not None:
                v=q(x["exact_hafi"]); check(v>=previous,"nondecreasing sweep")
                previous=v
        shortfalls[p]=summary[p,"-0.10"]["shortfall"]
        floors[p]=summary[p,"0.00"]["exact_hafi"]
        first_full[p]=next(x["factor"] for x in profile if x["exact_hafi"] is not None and q(x["exact_hafi"])==1)
    return {"inputs":len(cases),"calls":len(arr),"counts":dict(counts),"shortfalls_php":shortfalls,"essential_floor":floors,
            "first_sampled_full_fulfillment_factor":first_full,"feasible_exact_matches":counts["FEASIBLE"],
            "file_sha256":{name:digest(directory/name) for name in ("cases.json","runs.jsonl","summary.json","provenance.json")}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,default=Path("."))
    parser.add_argument("--budget-root",type=Path)
    args=parser.parse_args()
    root=args.repo
    c,refs=core(root)
    result={"status":"PASS","scope":"Archived scalar reaggregation, reference and sweep witnesses, sequential ledger arithmetic and published hashes; no fresh search or exhaustive reference rerun.",
            "core":c,"sequential":sequential(root),"interval":interval(root,refs),
            "budget_sensitivity":budget_sweep(args.budget_root or root/"v3_results/budget_sensitivity")}
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
