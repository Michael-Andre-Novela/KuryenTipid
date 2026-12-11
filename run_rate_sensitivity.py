#!/usr/bin/env python3
"""Prospective midcycle rate changes using the unmodified v2 GA."""
import csv, hashlib, json, platform
from pathlib import Path
from statistics import mean
import run_ga_study_v2 as ga
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'rate_results'
LEVELS=(-20,-10,0,10,20)
def rows(path):
    with (ROOT/path).open(newline='',encoding='utf-8') as f: return list(csv.DictReader(f))
def write(path, data):
    with (OUT/path).open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def summarize(runs):
    result=[]
    for hid in sorted({r['household'] for r in runs}):
        for pct in LEVELS:
            rs=[r for r in runs if r['household']==hid and r['rate_change_pct']==pct]
            fs=[r for r in rs if r['status']=='FEASIBLE']
            m=lambda seq,k: round(mean(r[k] for r in seq),9) if seq else ''
            result.append(dict(household=hid,rate_change_pct=pct,rate_php_per_kwh=rs[0]['rate_php_per_kwh'],trials=len(rs),feasible=len(fs),shortfalls=len(rs)-len(fs),continue_violations=sum(not r['continue_within_budget'] for r in rs),recovered=sum(not r['continue_within_budget'] for r in fs),mean_initial_hafi=m(rs,'initial_hafi'),mean_recalc_hafi=m(fs,'recalc_hafi'),mean_hafi_change=m(fs,'hafi_change'),mean_continue_php=m(rs,'continue_total_php'),mean_recalc_php=m(fs,'recalc_total_php'),mean_shortfall_php=m(rs,'shortfall_php'),mean_essential_rate_threshold=m(rs,'max_affordable_essential_rate')))
    return result
def process_plan(args):
    plan, profiles = args
    runs=[]
    hid=plan['scenario_id'].split('_')[0]; p=profiles[hid]; R0=p['rate']; seed=int(plan['seed']); B=float(plan['budget_php'])
    old=json.loads(plan['allocation_half_hours']); e0=ga.energy(p,old); v0=ga.hafi(p,old)
    D=p['billing_days']-ga.ELAPSED_DAYS; Ca=round(ga.ELAPSED_DAYS*R0*e0,2); em=ga.energy(p,ga.minimum(p))
    for pct in LEVELS:
        R=round(R0*(1+pct/100),2); newp=dict(p,rate=R)
        ga.validate_scenario(hid,B,Ca,D,R,p['billing_days'])
        allow=ga.allowance(B,Ca,D,R); cont=Ca+D*R*e0; cmin=Ca+D*R*em; feasible=cmin<=B+ga.TOL
        row=dict(household=hid,seed=seed,rate_change_pct=pct,original_rate_php_per_kwh=R0,rate_php_per_kwh=R,budget_php=B,incurred_php=Ca,elapsed_days=ga.ELAPSED_DAYS,remaining_days=D,allowance_kwh_day=round(allow,9),essential_kwh_day=round(em,9),essential_total_cost_php=round(cmin,6),max_affordable_essential_rate=round((B-Ca)/(D*em),9),shortfall_php=round(max(0,cmin-B),6),status='FEASIBLE' if feasible else 'ESSENTIAL_SHORTFALL',initial_plan_half_hours=json.dumps(old),initial_hafi=round(v0,9),initial_daily_kwh=round(e0,9),continue_total_php=round(cont,6),continue_within_budget=cont<=B+ga.TOL,recalc_half_hours='',recalc_hafi='',recalc_daily_kwh='',recalc_total_php='',recalc_within_budget='',recalc_essential_protected='',hafi_change='',first_gen_at_final='')
        if feasible:
            res=ga.ga_run(newp,allow,ga.MID_SEED_OFFSET+seed); x=res['best']; c=ga.projected_cost(newp,x,Ca,D); v=ga.hafi(newp,x)
            assert ga.within_bounds(newp,x) and c<=B+ga.TOL
            row.update(recalc_half_hours=json.dumps(x),recalc_hafi=round(v,9),recalc_daily_kwh=round(ga.energy(newp,x),9),recalc_total_php=round(c,6),recalc_within_budget=c<=B+ga.TOL,recalc_essential_protected=ga.essential_protected(newp,x),hafi_change=round(v-v0,9),first_gen_at_final=res['first_gen'])
        runs.append(row)
    return runs

def main():
    OUT.mkdir(exist_ok=True)
    profiles={p['id']:p for p in ga.load_inputs([])}
    plans=[r for r in rows('results/ga_independent_runs.csv') if r['scenario_id'].endswith('_moderate_constraint')]
    assert len(plans)==90
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=4) as pool:
        runs=[r for batch in pool.map(process_plan, [(p,profiles) for p in plans]) for r in batch]
    summary=summarize(runs); write('rate_runs.csv',runs); write('rate_summary.csv',summary)
    manifest=dict(python=platform.python_version(),rate_changes_pct=list(LEVELS),assumptions='First 15 days at original rate and planned consumption; round incurred spend to cents; new uniform prospective rate for remaining 15 days only; same moderate budget; no extra expenditure overrun.',recalc_seed_offset=ga.MID_SEED_OFFSET,ga_parameters=dict(population=ga.POP_SIZE,generations=ga.GENERATIONS,mutation_probability=ga.MUT_P,elites=ga.ELITES,tournament=ga.TOURNAMENT),input_hashes={p:sha(ROOT/p) for p in ['inputs/households.csv','inputs/activity_methods.csv','results/ga_independent_runs.csv','run_ga_study_v2.py','run_rate_sensitivity.py']},output_hashes={p:sha(OUT/p) for p in ['rate_runs.csv','rate_summary.csv']})
    (OUT/'rate_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Trials',len(runs),'feasible',sum(r['status']=='FEASIBLE' for r in runs))
    for r in summary: print(r['household'],r['rate_change_pct'],r['feasible'],r['continue_violations'],r['recovered'],r['mean_recalc_hafi'],r['mean_shortfall_php'])
if __name__=='__main__': main()
