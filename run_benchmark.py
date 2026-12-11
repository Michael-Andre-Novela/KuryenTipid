#!/usr/bin/env python3
"""Controlled GA vs SA benchmark, greedy baseline and exact enumeration.
Standard library only. Run: python run_benchmark.py
Preserves original v2 and ablation outputs.
"""
import hashlib, json, math, platform, random, statistics as st, sys, time
from fractions import Fraction as F
from functools import lru_cache
from itertools import product
from pathlib import Path
import run_ga_study_v2 as v2
from run_repair_ablation import initial_population, read_csv, write_csv

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'benchmark_results'
N=(v2.POP_SIZE-v2.ELITES)*v2.GENERATIONS
POINTS=(0,48,240,480,1200,2400,4800)


def exact_reference(p,s):
    # Independent exact rational objective and budget, no GA calls.
    acts=p['activities']; n=len(acts); fixed=F(str(p['fixed']))
    b,c,r=map(lambda k:F(str(s[k])),('budget_php','incurred_php','rate_php_per_kwh'))
    d=s['remaining_days']; ws=[F(str(a['watts']))/2000 for a in acts]
    ts=[a['target'] for a in acts]; best=bx=None; total=feasible=ties=0
    for x in product(*(range(a['minimum'],a['target']+1) for a in acts)):
        total+=1; e=fixed+sum(w*k for w,k in zip(ws,x))
        if c+d*r*e>b: continue
        feasible+=1; f=(sum(F(k,t) for k,t in zip(x,ts))/n,-e)
        if best is None or f>best: best,bx,ties=f,x,1
        elif f==best: ties+=1
    return best,bx,total,feasible,ties


def search(p,allow,initial,state,seed,method,ref):
    start=time.perf_counter()
    @lru_cache(maxsize=None)
    def cf(x): return v2.fitness(p,x)
    def fit(x): return cf(tuple(x))
    pop=[list(x) for x in initial]; best=max(pop,key=fit); bf=fit(best)
    init=bf; first=0 if bf==ref else None; hist={0:bf[0]}; count=0
    def observe(x,f):
        nonlocal best,bf,first,count
        count+=1
        if f>bf: best,bf=list(x),f
        if first is None and bf==ref: first=count
        if count in POINTS: hist[count]=bf[0]
    if method=='GA':
        rng=random.Random(); rng.setstate(state)
        for _ in range(v2.GENERATIONS):
            pop.sort(key=fit,reverse=True); new=pop[:v2.ELITES]
            while len(new)<v2.POP_SIZE:
                a=max(rng.sample(pop,v2.TOURNAMENT),key=fit)
                b=max(rng.sample(pop,v2.TOURNAMENT),key=fit)
                x=[a[i] if rng.random()<.5 else b[i] for i in range(len(a))]
                for i in range(len(x)):
                    if rng.random()<v2.MUT_P: x[i]+=rng.choice(v2.MUT_STEPS)
                x=v2.repair(p,x,allow); assert x is not None
                new.append(x); observe(x,fit(x))
            pop=new
    else:
        # Same 50 repaired initial draws, SA starts at the best one.
        rng=random.Random(seed+20000); ts=[a['target'] for a in p['activities']]; n=len(ts)
        # Energy term is bounded below the smallest positive HAFI difference.
        eps=1/(2*n*math.lcm(*ts)); emin=v2.energy(p,v2.minimum(p))
        span=v2.energy(p,v2.desired(p))-emin
        def score(f): return f[0]-eps*(-f[1]-emin)/span
        # Predefined temperature schedule, not tuned to results:
        # median one-half-hour HAFI loss has acceptance 0.8 -> 0.01.
        loss=st.median(1/(n*t) for t in ts); t0=loss/-math.log(.8); t1=loss/-math.log(.01)
        cur=list(best); curf=fit(cur)
        for k in range(N):
            x=list(cur); x[rng.randrange(n)]+=rng.choice(v2.MUT_STEPS)
            x=v2.repair(p,x,allow); assert x is not None
            f=fit(x); observe(x,f); temp=t0*(t1/t0)**(k/(N-1))
            if f>=curf or rng.random()<math.exp(min(0,(score(f)-score(curf))/temp)):
                cur,curf=x,f
    seconds=time.perf_counter()-start
    assert count==N and bf==fit(best) and bf<=ref
    assert v2.within_bounds(p,best) and v2.energy(p,best)<=allow+v2.TOL
    return best,bf,init,first,hist,seconds,cf.cache_info().misses


def main():
    OUT.mkdir(exist_ok=True)
    ps={p['id']:p for p in v2.load_inputs([])}
    old={(r['scenario_id'],int(r['seed'])):r for r in read_csv(ROOT/'results/ga_independent_runs.csv')}
    runs=[]; refs=[]; pairs=[]; summary=[]
    for s in v2.build_pilot_scenarios(ps.values()):
        sid=s['scenario_id']; p=ps[s['household']]
        allow=v2.allowance(s['budget_php'],s['incurred_php'],s['remaining_days'],s['rate_php_per_kwh'])
        f,bx,total,feasible,ties=exact_reference(p,s)
        row=dict(scenario_id=sid,household=p['id'],bounded_allocations=total,feasible_allocations=feasible,optimal_allocations=ties,exact_hafi='',exact_kwh_day='',exact_hafi_fraction='',exact_kwh_fraction='',exact_allocation_half_hours='',greedy_hafi='',greedy_kwh_day='',greedy_optimal='',greedy_allocation_half_hours='')
        refs.append(row)
        if f is None:
            assert s['status']=='ESSENTIAL_SHORTFALL'; continue
        assert s['status']=='FEASIBLE'
        ref=tuple(round(float(q),v2.FITNESS_DECIMALS) for q in f)
        gx=v2.repair(p,v2.desired(p),allow); gf=v2.fitness(p,gx); assert gf<=ref
        row.update(exact_hafi=ref[0],exact_kwh_day=-ref[1],exact_hafi_fraction=str(f[0]),exact_kwh_fraction=str(-f[1]),exact_allocation_half_hours=json.dumps(bx),greedy_hafi=gf[0],greedy_kwh_day=-gf[1],greedy_optimal=gf==ref,greedy_allocation_half_hours=json.dumps(gx))
        for seed in v2.SEEDS:
            initial,state=initial_population(p,allow,seed); arms={}
            for method in (('GA','SA') if seed%2==0 else ('SA','GA')):
                x,fit,init,hit,hist,secs,unique=search(p,allow,initial,state,seed,method,ref)
                if method=='GA': assert fit==v2.fitness(p,json.loads(old[sid,seed]['allocation_half_hours']))
                cost=v2.projected_cost(p,x,s['incurred_php'],s['remaining_days'])
                row=dict(scenario_id=sid,household=p['id'],seed=seed,method=method,initial_best_hafi=init[0],final_hafi=fit[0],final_kwh_day=-fit[1],exact_hafi=ref[0],exact_kwh_day=-ref[1],hafi_gap=round(ref[0]-fit[0],12),exact_optimum=fit==ref,first_optimum_proposal='' if hit is None else hit,initialization_draws=v2.POP_SIZE,search_proposals=N,unique_fitness_cache_misses=unique,search_seconds=round(secs,8),projected_total_php=round(cost,2),budget_php=s['budget_php'],essential_protected=v2.essential_protected(p,x),within_budget=cost<=s['budget_php']+1e-8,allocation_half_hours=json.dumps(x))
                row.update({f'hafi_p{k}':hist[k] for k in POINTS}); runs.append(row); arms[method]=(row,fit)
                assert row['essential_protected'] and row['within_budget']
            a,af=arms['GA']; b,bf=arms['SA']; assert a['initial_best_hafi']==b['initial_best_hafi']
            pairs.append(dict(scenario_id=sid,seed=seed,ga_final_hafi=a['final_hafi'],sa_final_hafi=b['final_hafi'],fitness_winner='GA' if af>bf else 'SA' if bf>af else 'tie',ga_exact=a['exact_optimum'],sa_exact=b['exact_optimum'],ga_first_optimum=a['first_optimum_proposal'],sa_first_optimum=b['first_optimum_proposal']))
        print(sid,'complete',flush=True)
    for sid in sorted({r['scenario_id'] for r in runs}):
        for method in ('GA','SA'):
            sub=[r for r in runs if r['scenario_id']==sid and r['method']==method]; hits=[r['first_optimum_proposal'] for r in sub if r['exact_optimum']]
            summary.append(dict(scenario_id=sid,method=method,runs=len(sub),exact_hits=len(hits),mean_final_hafi=round(st.mean(r['final_hafi'] for r in sub),12),std_final_hafi=round(st.stdev(r['final_hafi'] for r in sub),12),mean_hafi_gap=round(st.mean(r['hafi_gap'] for r in sub),12),max_hafi_gap=max(r['hafi_gap'] for r in sub),median_proposals_to_exact_if_hit=st.median(hits) if hits else '',median_search_seconds=round(st.median(r['search_seconds'] for r in sub),8),feasible_runs=sum(r['within_budget'] and r['essential_protected'] for r in sub),**{f'mean_hafi_p{k}':round(st.mean(r[f'hafi_p{k}'] for r in sub),12) for k in POINTS}))
    assert len(runs)==720 and len(pairs)==360 and len(refs)==15
    for name,data in [('benchmark_runs',runs),('benchmark_summary',summary),('exact_reference',refs),('paired_benchmark',pairs)]: write_csv(OUT/(name+'.csv'),data)
    digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    manifest=dict(python=sys.version,platform=platform.platform(),design='GA and SA use same 50 repaired draws (first replaced with essential seed); SA starts at best, GA retains population; same repair; 4800 proposals including duplicates; cached fitness both; runtime excludes shared initialization and enumeration; alternating order; no outcome-based tuning.',sa_temperature='Geometric cooling; median single half-hour HAFI loss accepted with probability 0.8 initially and 0.01 finally; seed+20000; lexicographic-equivalent acceptance score.',seeds=list(v2.SEEDS),post_initialization_proposals=N,paired_runs=len(pairs),total_runs=len(runs),input_hashes={str(f.relative_to(ROOT)):digest(f) for f in [ROOT/'run_benchmark.py',ROOT/'run_ga_study_v2.py',ROOT/'run_repair_ablation.py',*sorted((ROOT/'inputs').glob('*.csv')),ROOT/'results/ga_independent_runs.csv']},output_hashes={f.name:digest(f) for f in sorted(OUT.glob('*.csv'))})
    (OUT/'benchmark_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    for method in ('GA','SA'):
        sub=[r for r in runs if r['method']==method]; print(method,'exact',sum(r['exact_optimum'] for r in sub),'/',len(sub),'mean HAFI',st.mean(r['final_hafi'] for r in sub),'median seconds',st.median(r['search_seconds'] for r in sub),flush=True)
    print('Pair winners:',{k:sum(r['fitness_winner']==k for r in pairs) for k in ('GA','SA','tie')},flush=True)

if __name__=='__main__': main()
