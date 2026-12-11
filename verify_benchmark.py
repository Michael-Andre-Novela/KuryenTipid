#!/usr/bin/env python3
"""Independent exact checks of benchmark outputs (no optimizer imports)."""
import csv, hashlib, json, math, statistics as st
from fractions import Fraction as F
from itertools import product
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'benchmark_results'
def rows(path):
    with (ROOT/path).open(newline='',encoding='utf-8') as f: return list(csv.DictReader(f))
def near(a,b,tol=F('0.0000000000011')): return abs(a-F(str(b)))<=tol
def main():
    manifest=json.loads((OUT/'benchmark_manifest.json').read_text())
    for path,h in manifest['input_hashes'].items(): assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==h,path
    for path,h in manifest['output_hashes'].items(): assert hashlib.sha256((OUT/path).read_bytes()).hexdigest()==h,path
    houses={r['household_id']:r for r in rows('inputs/households.csv')}
    acts={hid:[] for hid in houses}
    for r in rows('inputs/activity_methods.csv'):
        if r['assumed_avg_watts'].strip(): acts[r['household_id']].append(tuple(F(r[k]) for k in ('assumed_avg_watts','essential_min_hours_day','desired_hours_day','max_method_hours_day')))
    scenarios={r['scenario_id']:r for r in rows('results/scenarios.csv')}
    refs={r['scenario_id']:r for r in rows('benchmark_results/exact_reference.csv')}
    assert len(refs)==len(scenarios)==15
    def evaluate(hid,x):
        a=acts[hid]; assert len(x)==len(a) and all(type(k) is int for k in x)
        hours=[F(k,2) for k in x]; assert all(L<=t<=T and t<=H for t,(_,L,T,H) in zip(hours,a))
        return sum(t/T for t,(_,L,T,H) in zip(hours,a))/len(a),-(F(houses[hid]['fixed_energy_kwh_per_day'])+sum(w*t/1000 for t,(w,L,T,H) in zip(hours,a)))
    def cost(s,fit): return F(s['incurred_php'])-F(s['remaining_days'])*F(s['rate_php_per_kwh'])*fit[1]
    exact={}; greedy_count=0
    for sid,s in scenarios.items():
        hid=s['household']; ref=refs[sid]; best=None; feasible=total=ties=0
        for x in product(*(range(int(2*L),int(2*T)+1) for _,L,T,H in acts[hid])):
            total+=1; fit=evaluate(hid,list(x))
            if cost(s,fit)>F(s['budget_php']):continue
            feasible+=1
            if best is None or fit>best:best,ties=fit,1
            elif fit==best:ties+=1
        assert (total,feasible,ties)==tuple(int(ref[k]) for k in ('bounded_allocations','feasible_allocations','optimal_allocations'))
        if best is None: assert s['status']=='ESSENTIAL_SHORTFALL' and not ref['exact_hafi']; continue
        exact[sid]=best; assert best==(F(ref['exact_hafi_fraction']),-F(ref['exact_kwh_fraction']))
        assert evaluate(hid,json.loads(ref['exact_allocation_half_hours']))==best
        greedy=evaluate(hid,json.loads(ref['greedy_allocation_half_hours'])); assert cost(s,greedy)<=F(s['budget_php'])
        assert near(greedy[0],ref['greedy_hafi']) and near(-greedy[1],ref['greedy_kwh_day'])
        assert (greedy==best)==(ref['greedy_optimal']=='True'); greedy_count+=greedy==best
    r=rows('benchmark_results/benchmark_runs.csv'); rmap={(q['scenario_id'],q['seed'],q['method']):q for q in r}
    assert len(r)==len(rmap)==720
    for (sid,seed,method),q in rmap.items():
        s=scenarios[sid]; fit=evaluate(s['household'],json.loads(q['allocation_half_hours']))
        assert cost(s,fit)<=F(s['budget_php']) and fit==exact[sid]
        assert near(fit[0],q['final_hafi']) and near(-fit[1],q['final_kwh_day']) and near(cost(s,fit),q['projected_total_php'],F('0.0051'))
        assert q['essential_protected']==q['within_budget']==q['exact_optimum']=='True' and F(q['hafi_gap'])==0
        assert q['search_proposals']=='4800' and q['initialization_draws']=='50' and 0<=int(q['first_optimum_proposal'])<=4800
        h=[F(q[f'hafi_p{k}']) for k in (0,48,240,480,1200,2400,4800)]
        assert h==sorted(h) and h[-1]==F(q['final_hafi']) and h[0]==F(q['initial_best_hafi'])
    pairs=rows('benchmark_results/paired_benchmark.csv'); assert len(pairs)==len({(q['scenario_id'],q['seed']) for q in pairs})==360
    firsts={'GA':0,'SA':0,'tie':0}
    for q in pairs:
        a,b=[rmap[q['scenario_id'],q['seed'],m] for m in ('GA','SA')]
        assert a['initial_best_hafi']==b['initial_best_hafi'] and q['fitness_winner']=='tie'
        assert q['ga_first_optimum']==a['first_optimum_proposal'] and q['sa_first_optimum']==b['first_optimum_proposal']
        ga,sa=int(q['ga_first_optimum']),int(q['sa_first_optimum']); firsts['GA' if ga<sa else 'SA' if sa<ga else 'tie']+=1
    summary=rows('benchmark_results/benchmark_summary.csv'); assert len(summary)==24
    for q in summary:
        sub=[x for x in r if x['scenario_id']==q['scenario_id'] and x['method']==q['method']]
        assert len(sub)==30 and q['exact_hits']==q['feasible_runs']=='30' and near(st.mean(F(x['final_hafi']) for x in sub),q['mean_final_hafi'])
    assert len(exact)==12 and greedy_count==8 and firsts=={'GA':96,'SA':78,'tie':186}
    print('PASS: benchmark hashes; all 15 exact enumerations including 3 infeasible cases; all 720 allocations exactly optimal; 360 paired ties; greedy 8/12; summaries and convergence checkpoints.')
if __name__=='__main__': main()
