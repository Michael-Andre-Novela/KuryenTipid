from pathlib import Path
import csv, random, statistics, json, zipfile, math

src=Path(__file__).resolve().parent
out=Path(__file__).resolve().parent
out.mkdir(parents=True,exist_ok=True)
def readcsv(n):
    with (src/n).open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
households=readcsv("households.csv")
methods=readcsv("activity_methods.csv")
profiles=[]
for h in households:
    acts=[dict(id=r["activity_id"],watts=float(r["assumed_avg_watts"]),minimum=int(float(r["essential_min_hours_day"])*2),target=int(float(r["desired_hours_day"])*2)) for r in methods if r["household_id"]==h["household_id"] and r["assumed_avg_watts"]]
    assert len({a["id"] for a in acts})==len(acts)
    profiles.append(dict(id=h["household_id"],name=h["profile"],fixed=float(h["fixed_energy_kwh_per_day"]),rate=float(h["assumed_effective_php_per_kwh"]),activities=acts))
def energy(p,x):
    return p["fixed"]+sum(a["watts"]*k*0.5/1000 for a,k in zip(p["activities"],x))
def score(p,x):
    return sum(k/a["target"] for a,k in zip(p["activities"],x))/len(x)
def minimum(p): return [a["minimum"] for a in p["activities"]]
def desired(p): return [a["target"] for a in p["activities"]]
def valid(p,x,allow):
    return all(a["minimum"]<=k<=a["target"] for a,k in zip(p["activities"],x)) and energy(p,x)<=allow+1e-9
def repair(p,x,allow):
    x=[max(a["minimum"],min(a["target"],int(k))) for a,k in zip(p["activities"],x)]
    # Remove optional half-hours with lowest HAFI gained per kWh, until affordable.
    while energy(p,x)>allow+1e-9:
        choices=[i for i,a in enumerate(p["activities"]) if x[i]>a["minimum"]]
        if not choices:return None
        i=max(choices,key=lambda i:p["activities"][i]["watts"]*p["activities"][i]["target"])
        x[i]-=1
    return x
def ga(p,allow,seed,pop_size=50,generations=100):
    rng=random.Random(seed)
    if energy(p,minimum(p))>allow+1e-9:return None
    pop=[]
    for _ in range(pop_size):
        x=[rng.randint(a["minimum"],a["target"]) for a in p["activities"]]
        pop.append(repair(p,x,allow))
    pop[0]=minimum(p)
    def fit(x):return (round(score(p,x),12),-energy(p,x))
    for _ in range(generations):
        pop.sort(key=fit,reverse=True)
        new=pop[:2]
        while len(new)<pop_size:
            a=max(rng.sample(pop,3),key=fit)
            b=max(rng.sample(pop,3),key=fit)
            child=[a[i] if rng.random()<0.5 else b[i] for i in range(len(a))]
            for i,act in enumerate(p["activities"]):
                if rng.random()<0.18:
                    child[i]+=rng.choice([-2,-1,1,2])
            fixed=repair(p,child,allow)
            new.append(fixed if fixed is not None else minimum(p))
        pop=new
    return max(pop,key=fit)
scenarios=[]
for p in profiles:
    em=energy(p,minimum(p)); ed=energy(p,desired(p))
    assert ed>em
    for kind,frac,incurred,days in [
        ("full_desired",1.10,0,30),
        ("moderate_constraint",0.55,0,30),
        ("tight_constraint",0.18,0,30),
        ("adaptive_midcycle",0.35,None,15),
        ("essential_shortfall",-0.10,0,30)]:
        if kind=="adaptive_midcycle":
            total_budget=round(30*p["rate"]*(em+0.55*(ed-em)),2)
            incurred=round(total_budget-15*p["rate"]*(em+frac*(ed-em)),2)
        else:
            total_budget=round(days*p["rate"]*(em+frac*(ed-em)),2)
        allow=(total_budget-incurred)/(days*p["rate"])
        scenarios.append(dict(scenario_id=p["id"]+"_"+kind,household=p["id"],type=kind,budget_php=total_budget,incurred_php=incurred,remaining_days=days,rate_php_per_kwh=p["rate"],allowance_kwh_day=round(allow,5),essential_kwh_day=round(em,5),desired_kwh_day=round(ed,5),shortfall_php=round(max(0,incurred+days*p["rate"]*em-total_budget),2),status="ESSENTIAL_SHORTFALL" if allow<em-1e-8 else "FEASIBLE"))
runs=[]
for s in scenarios:
    p=next(p for p in profiles if p["id"]==s["household"])
    if s["status"]!="FEASIBLE":continue
    allow=(s["budget_php"]-s["incurred_php"])/(s["remaining_days"]*s["rate_php_per_kwh"])
    for seed in range(30):
        x=ga(p,allow,seed)
        assert x is not None and valid(p,x,allow)
        runs.append(dict(scenario_id=s["scenario_id"],seed=seed,hafi=round(score(p,x),6),daily_kwh=round(energy(p,x),6),projected_total_php=round(s["incurred_php"]+s["remaining_days"]*s["rate_php_per_kwh"]*energy(p,x),2),budget_php=s["budget_php"],essential_protected=True,allocation_half_hours=json.dumps(x)))
def writecsv(path,records):
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
writecsv(out/"scenarios.csv",scenarios)
writecsv(out/"ga_independent_runs.csv",runs)
summary=[]
for s in scenarios:
    subset=[r for r in runs if r["scenario_id"]==s["scenario_id"]]
    summary.append(dict(scenario_id=s["scenario_id"],status=s["status"],shortfall_php=s["shortfall_php"],mean_hafi=round(statistics.mean(r["hafi"] for r in subset),5) if subset else "",min_hafi=round(min(r["hafi"] for r in subset),5) if subset else "",max_hafi=round(max(r["hafi"] for r in subset),5) if subset else "",runs=len(subset)))
writecsv(out/"ga_summary.csv",summary)
