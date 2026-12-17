"""Read-only, deterministic operator/repair replay on tiny synthetic fixtures.

Use python -m tools.verify_v3_ga_methodology from the repository root.
Runs the unchanged primary search settings on two fixtures, two grids, and
paired no-evolution controls on the shared-resource fixture. No archived runs
or performance conclusions are replaced. Independently enumerates tiny method
matrices, then replays RNG, repair choices, retention, and work accounting.
"""
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import random

import kuryentipid_v3
from kuryentipid_v3.model import parse_scenario
from kuryentipid_v3.decoder import decode
from kuryentipid_v3.search import run_search

ROOT = Path(kuryentipid_v3.__file__).resolve().parent.parent


def require(condition, detail):
    if not condition:
        raise AssertionError(detail)


def make_fixture(name, interval):
    if name == "shared_budget":
        activities = [("a", .5, 1.5), ("b", .5, 1.5)]
        devices = [("shared", 1.5), ("paid", .5)]
        methods = [("a_shared", "a", "shared", 1.5, 60),
                   ("b_shared", "b", "shared", 1.5, 60),
                   ("b_paid", "b", "paid", .5, 180)]
        budget = ".09"
    else:
        activities = [("a", .5, 1), ("b", .5, .5)]
        devices = [("shared", 1), ("paid", .5)]
        methods = [("a_free", "a", "shared", 1, 0),
                   ("b_free", "b", "shared", .5, 0),
                   ("b_paid", "b", "paid", .5, 100)]
        budget = "0"
    return {
        "schema_version": "kuryentipid.v3.input/1",
        "scenario_id": f"methodology-{name}-{interval}",
        "provenance": "Synthetic correctness fixture, not household evidence",
        "interval_minutes": interval, "budget_php": budget,
        "incurred_php": "0", "remaining_days": 1, "rate_php_per_kwh": "1",
        "activities": [{"activity_id": a, "essential_hours": l, "desired_hours": t}
                       for a, l, t in activities],
        "appliances": [{"appliance_id": k, "quantity": 1,
                        "available_hours_per_unit": h, "reserved_device_hours": 0,
                        "physical_unit_ids": [k+"-1"]} for k, h in devices],
        "methods": [{"method_id": m, "activity_id": a, "appliance_id": k,
                     "approved": True, "max_hours_day": h, "average_watts": w}
                    for m, a, k, h, w in methods],
    }


def independent_table(raw):
    """Enumerate method counts directly; does not call the decoder or verifier."""
    d = F(raw["interval_minutes"], 60)
    ids = tuple(a["activity_id"] for a in raw["activities"])
    lo = tuple(int(F(a["essential_hours"])/d) for a in raw["activities"])
    hi = tuple(int(F(a["desired_hours"])/d) for a in raw["activities"])
    cap = {k["appliance_id"]: int(F(k["available_hours_per_unit"])/d)
           for k in raw["appliances"]}
    methods = raw["methods"]
    exact, count = {}, 0
    for y in product(*(range(int(F(m["max_hours_day"])/d)+1) for m in methods)):
        count += 1
        z = tuple(sum(v for m, v in zip(methods, y) if m["activity_id"] == a) for a in ids)
        if not all(l <= v <= t for l, v, t in zip(lo,z,hi)):
            continue
        if any(sum(v for m,v in zip(methods,y) if m["appliance_id"] == k)>c for k,c in cap.items()):
            continue
        energy = sum((F(m["average_watts"])*d*v/1000 for m,v in zip(methods,y)), F(0))
        exact[z] = min(exact.get(z, energy), energy)
    return ids, lo, hi, exact, count


class Replay:
    def __init__(self, raw, scenario, table):
        self.raw, self.s = raw, scenario
        self.ids, self.lo, self.hi, self.exact, self.matrix_count = table
        self.cache = {}
        self.requests = 0
        self.reasons = Counter()
        self.budget = F(raw["budget_php"])
        self.loss = [F(1,len(self.ids)*t) for t in self.hi]
        self.costs = {m["method_id"]: F(m["average_watts"])*F(raw["interval_minutes"],60)/1000
                      for m in raw["methods"]}

    def get(self, z):
        self.requests += 1
        if z not in self.cache:
            decoded = decode(self.s, dict(zip(self.ids,z)))
            if z not in self.exact:
                require(decoded.status == "AGGREGATE_PHYSICAL_INFEASIBLE", "enumerated infeasible vector")
                cert = decoded.certificate
                require(cert.cut_capacity_units == cert.delivered_units < sum(z), "failed cut")
                require(sum(edge.capacity_units for edge in cert.cut_edges)==cert.cut_capacity_units, "cut sum")
            else:
                require(decoded.status == "FEASIBLE", "enumerated feasible vector")
                require(decoded.total_energy_kwh == self.exact[z], "conditional minimum energy")
                require(decoded.hafi == sum((F(v,t) for v,t in zip(z,self.hi)),F(0))/len(z), "HAFI")
                require(decoded.projected_cost_php == self.exact[z], "fixture expense")
                allocation = dict(decoded.allocation_units)
                methods = self.raw["methods"]
                delta = F(self.raw["interval_minutes"],60)
                require(set(allocation)==set(self.costs) and len(allocation)==len(decoded.allocation_units),"allocation IDs")
                require(all(type(allocation[m["method_id"]]) is int and 0<=allocation[m["method_id"]]<=F(m["max_hours_day"])/delta for m in methods),"method bounds")
                require(tuple(sum(allocation[m["method_id"]] for m in methods if m["activity_id"]==a) for a in self.ids)==z,"allocation totals")
                require(all(sum(allocation[m["method_id"]] for m in methods if m["appliance_id"]==k["appliance_id"])<=F(k["available_hours_per_unit"])/delta for k in self.raw["appliances"]),"shared capacity")
                require(sum((allocation[m]*e for m,e in self.costs.items()),F(0))==self.exact[z],"allocation energy")
                require(decoded.within_budget == (self.exact[z]<=self.budget),"budget flag")
            self.cache[z] = decoded
        return self.cache[z]

    def evaluate(self, raw, clipped, final, steps, initial_status, initial_budget):
        z = tuple(max(l,min(t,v)) for l,t,v in zip(self.lo,self.hi,raw))
        require(z == clipped, "clipping")
        first = self.get(z)
        verdict = None if z not in self.exact else self.exact[z] > self.budget
        require((first.status, verdict) == (initial_status, initial_budget), "initial verdict")
        # First call is reused for the first iteration; subsequent calls follow deletions.
        dec = first
        require(len(steps) <= sum(v-l for v,l in zip(z,self.lo)), "termination bound")
        for step in steps:
            optional = [i for i,(v,l) in enumerate(zip(z,self.lo)) if v>l]
            if z not in self.exact:
                affected = set(dec.certificate.affected_activity_ids)
                candidates = [i for i in optional if self.ids[i] in affected]
                require(bool(candidates), "optional activity crosses failed cut")
                i = min(candidates,key=lambda j:(self.loss[j],self.ids[j]))
                reason, q = "physical", None
            else:
                require(self.exact[z]>self.budget, "repair cannot delete from affordable vector")
                allocation = dict(dec.allocation_units)
                saving = {i:max((self.costs[m["method_id"]] for m in self.raw["methods"]
                                 if m["activity_id"]==self.ids[i] and allocation[m["method_id"]]>0),default=F(0))
                          for i in optional}
                positive = [i for i in optional if saving[i]>0]
                if positive:
                    i = min(positive,key=lambda j:(self.loss[j]/saving[j],self.ids[j]))
                    reason,q = "budget",saving[i]
                else:
                    i = min(optional,key=lambda j:(self.loss[j],self.ids[j]))
                    reason,q = "zero_saving",F(0)
            require((step.reason,step.activity_id,step.before_units,step.after_units,
                     step.hafi_loss,step.guaranteed_saving_kwh)==
                    (reason,self.ids[i],z[i],z[i]-1,self.loss[i],q),"repair choice")
            old = z
            z = tuple(v-int(j==i) for j,v in enumerate(z))
            if q is not None:
                require(self.exact[z] <= self.exact[old]-q,"guaranteed saving bound")
            self.reasons[reason] += 1
            dec = self.get(z)
        require(z == final and z in self.exact and self.exact[z]<=self.budget,"final feasibility")
        return (dec.hafi,-dec.total_energy_kwh,z,dec.allocation_units)


def canonical(c):
    return (-c[0],-c[1],c[2],c[3])


def summary(candidate):
    return (*candidate.fitness,candidate.units,candidate.decoded.allocation_units)


def stream(seed, role):
    return int.from_bytes(sha256(f"kuryentipid.v3.rng/1|{seed}|{role}".encode()).digest(),"big")


def replay(raw, scenario, table, arm, seed=17):
    result = run_search(scenario, seed=seed, arm=arm)
    require(result.status=="FEASIBLE" and result.validated,"primary run failed")
    settings = result.settings
    require((settings.population_size, settings.generations, settings.elite_count,
             settings.tournament_size, settings.mutation_probability, settings.cache_capacity)
            == (50,100,2,3,F(9,50),10000),"primary settings")
    require((result.seed_roles.initialization_seed,result.seed_roles.search_seed)
            == (stream(seed,"initialization"),stream(seed,arm)),"RNG streams")
    init = random.Random(stream(seed,"initialization"))
    rng = random.Random(stream(seed,arm))
    model = Replay(raw,scenario,table)
    def sample(r):
        return tuple(r.randint(l,t) for l,t in zip(model.lo,model.hi))
    require(len(result.initial_records)==50 and len(result.proposals)==4800 and len(result.generations)==101,"trace sizes")
    population = []
    for i, record in enumerate(result.initial_records):
        origin, expected = ("essential_seed",model.lo) if i==0 else (("repaired_target",model.hi) if i==1 else ("random_initial",sample(init)))
        r = record.repair
        require((record.index,record.origin,r.raw_units)==(i,origin,expected),"initial vector")
        c = model.evaluate(expected,r.clipped_units,r.final_units,r.steps,r.initial_status,r.initial_budget_violation)
        require(r.clipped_genes==sum(a!=b for a,b in zip(expected,r.clipped_units)),"initial clipping count")
        require(c==summary(record.candidate),"initial fitness")
        population.append(c)
    require(tuple(population)==tuple(map(summary,result.initial_population)),"initial population")
    require(min(population,key=canonical)==summary(result.initial_best),"initial best")
    require(population[1]==summary(result.repaired_target),"repair-only reference")
    require(summary(result.generations[0].best)==min(population,key=canonical),"generation zero")
    def tournament():
        draws = [population[rng.randrange(50)] for _ in range(3)]
        return max(draws,key=lambda c:c[:2])
    for gen in range(1,101):
        next_pop = sorted(population,key=canonical)[:2]
        for record in result.proposals[(gen-1)*48:gen*48]:
            if arm=="ga":
                p1,p2=tournament()[2],tournament()[2]
                vals=[a if rng.randrange(2)==0 else b for a,b in zip(p1,p2)]
                for k in range(len(vals)):
                    if rng.randrange(50)<9:
                        vals[k] += rng.choice((-2,-1,1,2))
                proposal,parents=tuple(vals),(p1,p2)
            else:
                proposal,parents=sample(rng),()
            require((record.generation,record.raw_units,record.parents_units)==(gen,proposal,parents),"proposal RNG/parents")
            c=model.evaluate(proposal,record.clipped_units,record.repaired_units,record.steps,record.initial_status,record.initial_budget_violation)
            require(record.clipped_genes==sum(a!=b for a,b in zip(proposal,record.clipped_units)),"proposal clipping count")
            require(c[:2]==record.final_fitness,"proposal fitness")
            next_pop.append(c)
        old=min(population,key=canonical)
        population=next_pop
        best=min(population,key=canonical)
        require(best[:2]>=old[:2],"elitism")
        g=result.generations[gen]
        require((g.generation,g.proposals_completed,g.cumulative_proposals,g.distinct_population,summary(g.best))==
                (gen,48,gen*48,len({c[2] for c in population}),best),"generation retention")
    require(best==summary(result.final_best),"final best")
    require(result.attribution.first_final_best_generation==next(g.generation for g in result.generations if g.best.fitness==best[:2]),"first attainment")
    w=result.work
    require((w.initial.attempted,w.initial.completed,w.search.attempted,w.search.completed,w.configured_proposal_budget,w.precheck_decoder_calls,w.final_verifications)==
            (50,50,4800,4800,4800,1,1),"work totals")
    require((w.cache.requests,w.cache.misses,w.cache.hits,w.cache.entries,w.cache.unique_vectors,w.cache.evictions,w.cache.failures)==
            (model.requests,len(model.cache),model.requests-len(model.cache),len(model.cache),len(model.cache),0,0),"cache accounting")
    require(w.cache.augmentations==sum(d.augmentations for d in model.cache.values()),"augmentation accounting")
    for reason in ("physical","budget","zero_saving"):
        require(model.reasons[reason]==getattr(w.initial,reason+"_deletions")+getattr(w.search,reason+"_deletions"),"repair counters")
    return {"initial_candidates":50,"post_initial_proposals":4800,"generations":100,
            "repair_deletions":dict(sorted(model.reasons.items())),
            "decoder_requests":w.cache.requests,"decoder_cache_misses":w.cache.misses,
            "first_final_best_generation":result.attribution.first_final_best_generation,
            "final_fitness":[str(x) for x in best[:2]]}, tuple(map(summary,result.initial_population))


def main():
    out={"status":"PASS","master_seed":17,"settings":{"population":50,"generations":100,"elites":2,"tournament_size":3,"mutation_probability":"9/50","cache_capacity":10000},"runs":{},"engine_sha256":{}}
    # Source hashes accompany the deterministic trace verification.
    for path in sorted((ROOT/"kuryentipid_v3").glob("*.py")):
        out["engine_sha256"][str(path.relative_to(ROOT))]=sha256(path.read_bytes()).hexdigest()
    matrix_count=0
    all_reasons=Counter()
    for name in ("shared_budget","zero_saving"):
        for interval in (30,15):
            raw=make_fixture(name,interval)
            table=independent_table(raw)
            matrix_count+=table[-1]
            s=parse_scenario(raw)
            row, initial=replay(raw,s,table,"ga")
            out["runs"][f"{name}-{interval}-ga"]=row
            all_reasons.update(row["repair_deletions"])
            if name=="shared_budget":
                control, same=replay(raw,s,table,"random")
                require(initial==same,"matched initialization")
                out["runs"][f"{name}-{interval}-control"]=control
                all_reasons.update(control["repair_deletions"])
    require(all(all_reasons[r]>0 for r in ("physical","budget","zero_saving")),"each repair branch exercised")
    out["matrix_candidates_enumerated"]=matrix_count
    out["totals"]={
        "runs": len(out["runs"]), "ga_runs":4,"matched_control_runs":2,
        "initial_candidates":sum(r["initial_candidates"] for r in out["runs"].values()),
        "post_initial_proposals":sum(r["post_initial_proposals"] for r in out["runs"].values()),
        "generations":sum(r["generations"] for r in out["runs"].values()),
        "repair_deletions":dict(sorted(all_reasons.items())),
    }
    print(json.dumps(out,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
