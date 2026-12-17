"""Read-only verification of the documented frozen core household inputs."""
import csv
import hashlib
import json
import sys
from fractions import Fraction as F
from pathlib import Path

def require(condition, message):
    if not condition:
        raise ValueError(message)

def records(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))

def verify(root):
    manifest_path = root / "inputs/v3/core_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    source_hashes = {}
    for path, meta in manifest["source_files"].items():
        digest = hashlib.sha256((root/path).read_bytes()).hexdigest()
        require(digest == meta["sha256"], f"Source hash mismatch: {path}")
        source_hashes[path] = digest
    households = {r["household_id"]: r for r in records(root/"inputs/households.csv")}
    methods = records(root/"inputs/activity_methods.csv")
    budget_rows = {r["scenario_id"]: r for r in records(root/"results/scenarios.csv")}
    profile_summary = {}
    for h, data in households.items():
        rows = [r for r in methods if r["household_id"] == h and r["assumed_avg_watts"]]
        fixed = F(data["fixed_energy_kwh_per_day"])
        energy = lambda key: fixed + sum(F(r["assumed_avg_watts"])*F(r[key])/1000 for r in rows)
        emin, edes = energy("essential_min_hours_day"), energy("desired_hours_day")
        floor = sum((F(r["essential_min_hours_day"])/F(r["desired_hours_day"]) for r in rows), F(0))/len(rows)
        days, rate = int(data["billing_days"]), F(data["assumed_effective_php_per_kwh"])
        for label in ("tight_constraint","moderate_constraint","full_desired"):
            r = budget_rows[f"{h}_{label}"]
            require(F(r["essential_kwh_day"]) == emin and F(r["desired_kwh_day"]) == edes, f"{h} basis energy mismatch")
            alpha = {"tight_constraint":F(".18"),"moderate_constraint":F(".55"),"full_desired":F("1.10")}[label]
            require(F(r["budget_php"]) == round(days*rate*(emin+alpha*(edes-emin)),2), f"{h} budget mismatch")
        profile_summary[h] = {"activities":len(rows),"fixed_kwh_day":str(fixed),"essential_kwh_day":str(emin),"desired_kwh_day":str(edes),"essential_cost_php":str(days*rate*emin),"essential_hafi":str(floor)}
    seen = set()
    for cell in manifest["cells"]:
        h, regime, model = [cell[k] for k in ("household_id","capacity_regime","model")]
        data = households[h]
        sid = cell["scenario_id"]
        s = manifest["scenarios"][sid]
        seen.add(sid)
        rows = [r for r in methods if r["household_id"] == h and r["assumed_avg_watts"]]
        acts = {a["activity_id"]: a for a in s["activities"]}
        appliances = {a["appliance_id"]: a for a in s["appliances"]}
        actual = {m["method_id"]: m for m in s["methods"]}
        require(len(acts)==len(rows) and set(acts)=={r["activity_id"] for r in rows}, f"{sid} activities")
        require(set(appliances)=={r["device_id"] for r in rows}, f"{sid} inventory")
        require(s["remaining_days"]==int(data["billing_days"]) and F(s["rate_php_per_kwh"])==F(data["assumed_effective_php_per_kwh"]), f"{sid} financial settings")
        require(F(s["fixed_energy_kwh_day"])==F(data["fixed_energy_kwh_per_day"]) and F(s["committed_energy_kwh_day"])==F(s["incurred_php"])==0, f"{sid} fixed/committed/accrued")
        require(F(s["budget_php"])==F(budget_rows[cell["archived_budget_scenario_id"]]["budget_php"]), f"{sid} budget")
        for r in rows:
            a, m, d = acts[r["activity_id"]], actual[r["method_id"]], appliances[r["device_id"]]
            require(F(a["essential_hours"])==F(r["essential_min_hours_day"]) and F(a["desired_hours"])==F(r["desired_hours_day"]), f"{sid} activity hours")
            require(m["approved"] and m["activity_id"]==r["activity_id"] and m["appliance_id"]==r["device_id"] and F(m["average_watts"])==F(r["assumed_avg_watts"]) and F(m["max_hours_day"])==F(r["max_method_hours_day"]), f"{sid} original method")
            require(d["quantity"]==1 and F(d["reserved_device_hours"])==0 and len(d["physical_unit_ids"])==1, f"{sid} device quantity and reserves")
            if r["device_id"] == "laptop":
                lo, hi = F(a["essential_hours"]), F(a["desired_hours"])
                cap = hi+F(acts["entertainment"]["desired_hours"]) if regime=="loose" else lo+(hi-lo)/2
            else:
                cap = F(r["max_method_hours_day"])
            require(F(d["available_hours_per_unit"])==cap, f"{sid} cap")
        expected = {r["method_id"] for r in rows}
        # Restricted inputs may retain the inactive entertainment edge. It must not be approved.
        if h != "H01":
            alt = actual.get("entertainment_laptop")
            if alt is not None:
                expected.add("entertainment_laptop")
                require(alt["approved"]==(model=="extended") and alt["appliance_id"]=="laptop" and alt["activity_id"]=="entertainment" and F(alt["average_watts"])==55 and F(alt["max_hours_day"])==F(acts["entertainment"]["desired_hours"]), f"{sid} alternate method")
            else:
                require(model=="restricted", f"{sid} missing extended edge")
        require(set(actual)==expected, f"{sid} method inventory")
    require(seen==set(manifest["scenarios"]), "Scenario coverage")
    return {"status":"PASS","unique_scenarios_checked":len(seen),"logical_cells_checked":len(manifest["cells"]),"profiles":profile_summary,"manifest_sha256":hashlib.sha256(manifest_path.read_bytes()).hexdigest(),"source_sha256":source_hashes}

if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd()),indent=2,sort_keys=True))
