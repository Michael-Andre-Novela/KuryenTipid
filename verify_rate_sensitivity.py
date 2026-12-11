#!/usr/bin/env python3
"""Independent exact arithmetic validation and exhaustive reference for the rate study."""
import csv, hashlib, json
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from statistics import mean
ROOT=Path(__file__).resolve().parent

def rows(path):
    with (ROOT/path).open(newline='',encoding='utf-8') as f: return list(csv.DictReader(f))
def near(a,b,tol=F('0.000000001')): return abs(a-F(str(b)))<=tol
def main():
    m=json.loads((ROOT/'rate_results/rate_manifest.json').read_text())
    for name,h in m['input_hashes'].items(): assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h,name
    for name,h in m['output_hashes'].items(): assert hashlib.sha256((ROOT/'rate_results'/name).read_bytes()).hexdigest()==h,name
    H={r['household_id']:r for r in rows('inputs/households.csv')}
    A={hid:[] for hid in H}
    for r in rows('inputs/activity_methods.csv'):
        if r['assumed_avg_watts'].strip(): A[r['household_id']].append(tuple(F(r[k]) for k in ('assumed_avg_watts','essential_min_hours_day','desired_hours_day','max_method_hours_day')))
    def evaluate(hid,x):
        a=A[hid]; assert len(x)==len(a) and all(type(k) is int for k in x)
        hours=[F(k,2) for k in x]; assert all(L<=t<=T and t<=cap for t,(_,L,T,cap) in zip(hours,a))
        return (sum(t/T for t,(_,L,T,cap) in zip(hours,a))/len(a),-(F(H[hid]['fixed_energy_kwh_per_day'])+sum(w*t/1000 for t,(w,L,T,cap) in zip(hours,a))))
    possible={h:[evaluate(h,list(x)) for x in product(*(range(int(2*L),int(2*T)+1) for _,L,T,_ in A[h]))] for h in H}
    plans={(r['scenario_id'],r['seed']):r for r in rows('results/ga_independent_runs.csv')}
    controls={(r['household'],r['seed']):r for r in rows('results/midcycle_runs.csv') if F(r['overrun_fraction'])==0}
    runs=rows('rate_results/rate_runs.csv'); assert len(runs)==len({(r['household'],r['seed'],r['rate_change_pct']) for r in runs})==450
    exact={}; counts={'feasible':0,'violations':0,'recovered':0,'shortfalls':0,'optimal':0,'control':0,'improved_on_rate_decrease':0}
    for r in runs:
        hid=r['household']; seed=r['seed']; pct=F(r['rate_change_pct']); B,Ca,D,R,R0=map(F,[r['budget_php'],r['incurred_php'],r['remaining_days'],r['rate_php_per_kwh'],r['original_rate_php_per_kwh']]); assert R0==F(H[hid]['assumed_effective_php_per_kwh']) and R==R0*(1+pct/100)
        assert D==F(r['elapsed_days'])==15 and pct in (-20,-10,0,10,20)
        old=plans[hid+'_moderate_constraint',seed]; assert F(old['budget_php'])==B and json.loads(old['allocation_half_hours'])==json.loads(r['initial_plan_half_hours'])
        v0,neg_e0=evaluate(hid,json.loads(r['initial_plan_half_hours'])); e0=-neg_e0
        assert near(v0,r['initial_hafi']) and near(e0,r['initial_daily_kwh']) and near(Ca,15*R0*e0,F('0.005'))
        allow=(B-Ca)/(D*R); em=-max(f[1] for f in possible[hid]); cmin=Ca+D*R*em; c0=Ca+D*R*e0
        assert near(allow,r['allowance_kwh_day']) and near(em,r['essential_kwh_day']) and near(cmin,r['essential_total_cost_php']) and near((B-Ca)/(D*em),r['max_affordable_essential_rate'])
        assert near(c0,r['continue_total_php']) and (c0<=B)==(r['continue_within_budget']=='True') and near(max(0,cmin-B),r['shortfall_php'])
        counts['violations']+=c0>B
        key=(hid,allow)
        if key not in exact: exact[key]=max((f for f in possible[hid] if -f[1]<=allow),default=None)
        if cmin>B:
            assert r['status']=='ESSENTIAL_SHORTFALL' and not r['recalc_half_hours'] and exact[key] is None; counts['shortfalls']+=1; continue
        assert r['status']=='FEASIBLE'; fit=evaluate(hid,json.loads(r['recalc_half_hours'])); v,e=fit[0],-fit[1]; c=Ca+D*R*e
        assert c<=B and r['recalc_within_budget']==r['recalc_essential_protected']=='True'
        assert near(v,r['recalc_hafi']) and near(e,r['recalc_daily_kwh']) and near(c,r['recalc_total_php']) and near(v-v0,r['hafi_change'])
        assert fit==exact[key],(hid,pct,seed,fit,exact[key]); counts['optimal']+=1; counts['feasible']+=1; counts['recovered']+=c0>B
        if pct<0: counts['improved_on_rate_decrease']+=v>v0
        if pct==0:
            ctrl=controls[hid,seed]; assert json.loads(ctrl['recalc_half_hours'])==json.loads(r['recalc_half_hours']); counts['control']+=1
    summary=rows('rate_results/rate_summary.csv'); assert len(summary)==15
    for q in summary:
        sub=[r for r in runs if r['household']==q['household'] and r['rate_change_pct']==q['rate_change_pct']]; fs=[r for r in sub if r['status']=='FEASIBLE']
        assert len(sub)==int(q['trials'])==30 and len(fs)==int(q['feasible']) and len(sub)-len(fs)==int(q['shortfalls'])
        assert sum(r['continue_within_budget']=='False' for r in sub)==int(q['continue_violations']) and sum(r['continue_within_budget']=='False' for r in fs)==int(q['recovered'])
        assert near(mean(F(r['initial_hafi']) for r in sub),q['mean_initial_hafi'])
        if fs: assert near(mean(F(r['recalc_hafi']) for r in fs),q['mean_recalc_hafi']) and near(mean(F(r['hafi_change']) for r in fs),q['mean_hafi_change'])
    assert counts==dict(feasible=450,violations=180,recovered=180,shortfalls=0,optimal=450,control=90,improved_on_rate_decrease=180),counts
    print('PASS:',counts,'distinct household/allowance exact checks:',len(exact))
if __name__=='__main__': main()
