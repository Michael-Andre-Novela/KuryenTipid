#!/usr/bin/env python3
"""Verify archived file integrity and recorded allocations without running a GA."""
import csv, hashlib, json, statistics
from pathlib import Path
from fractions import Fraction as F
ROOT=Path(__file__).resolve().parent

def rows(p):
    with (ROOT/p).open(newline='',encoding='utf-8') as f: return list(csv.DictReader(f))

def check_hash(path, expected):
    assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==expected, f'Hash mismatch: {path}'

def near(a,b,tol=F('0.000001')): return abs(a-F(str(b)))<=tol

def main():
    m=json.loads((ROOT/'results/run_manifest.json').read_text())
    check_hash('run_ga_study_v2.py',m['script_sha256'])
    for name,h in m['input_sha256'].items(): check_hash('inputs/'+name,h)
    for name,h in m['output_sha256'].items(): check_hash('results/'+name,h)
    for line in (ROOT/'original_pilot/SHA256SUMS.txt').read_text().splitlines():
        if line.strip():
            h,name=line.split(None,1); check_hash('original_pilot/'+name,h)
    a=json.loads((ROOT/'ablation_results/ablation_manifest.json').read_text())
    for name,h in a['input_hashes'].items(): check_hash(name,h)
    for name,h in a['output_hashes'].items(): check_hash('ablation_results/'+name,h)
    H={r['household_id']:r for r in rows('inputs/households.csv')}
    A={hid:[] for hid in H}
    for r in rows('inputs/activity_methods.csv'):
        if r['assumed_avg_watts'].strip():
            A[r['household_id']].append(tuple(F(r[k]) for k in ('assumed_avg_watts','essential_min_hours_day','desired_hours_day','max_method_hours_day')))
    def eval_x(hid, x):
        assert len(x)==len(A[hid]) and all(type(k) is int for k in x)
        hours=[F(k,2) for k in x]
        assert all(L<=t<=T and t<=cap for t,(_,L,T,cap) in zip(hours,A[hid]))
        return (F(H[hid]['fixed_energy_kwh_per_day'])+sum(W*t/1000 for t,(W,L,T,cap) in zip(hours,A[hid])),
            sum(t/T for t,(W,L,T,cap) in zip(hours,A[hid]))/len(hours))
    def e_min(hid): return F(H[hid]['fixed_energy_kwh_per_day'])+sum(W*L/1000 for W,L,T,cap in A[hid])
    S={r['scenario_id']:r for r in rows('results/scenarios.csv')}
    P=rows('results/ga_independent_runs.csv'); Pmap={(r['scenario_id'],int(r['seed'])):r for r in P}
    assert len(P)==len(Pmap)==360
    for r in S.values():
        B,Ca,D,R=map(F,[r['budget_php'],r['incurred_php'],r['remaining_days'],r['rate_php_per_kwh']])
        short=max(0,Ca+D*R*e_min(r['household'])-B)
        assert near(short,r['shortfall_php'],F('0.0051')) and (short==0)==(r['status']=='FEASIBLE')
    def validate_run(r,sc,energy_key,hafi_key,allocation_key,cost_key):
        e,v=eval_x(sc['household'],json.loads(r[allocation_key]))
        cost=F(sc['incurred_php'])+F(sc['remaining_days'])*F(sc['rate_php_per_kwh'])*e
        assert cost<=F(sc['budget_php']) and near(e,r[energy_key]) and near(v,r[hafi_key]) and near(cost,r[cost_key],F('0.0051'))
        assert r['essential_protected']=='True' and r['within_budget']=='True'
        return (v,-e)
    for r in P: validate_run(r,S[r['scenario_id']],'daily_kwh','hafi','allocation_half_hours','projected_total_php')
    M=rows('results/midcycle_runs.csv')
    assert len(M)==len({(r['scenario_id'],r['seed']) for r in M})==450
    feasible=continued_over=recovered=shortfalls=0
    for r in M:
        hid=r['household']; R=F(H[hid]['assumed_effective_php_per_kwh']); B,Ca,D=map(F,[r['budget_php'],r['incurred_php'],r['remaining_days']])
        x=json.loads(r['initial_plan_half_hours']); old=Pmap[(hid+'_moderate_constraint',int(r['seed']))]
        assert x==json.loads(old['allocation_half_hours'])
        e0,v0=eval_x(hid,x); planned=15*R*e0; c0=Ca+D*R*e0
        assert near(planned,r['planned_half_cycle_spend_php'],F('0.0051')) and near(planned*(1+F(r['overrun_fraction'])),Ca,F('0.0051'))
        assert near(c0,r['continue_projected_total_php'],F('0.0051')) and (c0<=B)==(r['continue_within_budget']=='True')
        assert near(max(0,c0-B),r['continue_budget_overrun_php'],F('0.0051'))
        continued_over+=c0>B
        short=max(0,Ca+D*R*e_min(hid)-B); assert near(short,r['shortfall_php'],F('0.0051'))
        assert (short==0)==(r['status']=='FEASIBLE')
        if short==0:
            e1,v1=eval_x(hid,json.loads(r['recalc_half_hours'])); c1=Ca+D*R*e1
            assert c1<=B and near(v1,r['recalc_hafi']) and near(e1,r['recalc_kwh']) and near(c1,r['recalc_projected_total_php'],F('0.0051'))
            assert r['recalc_within_budget']=='True' and r['recalc_essential_protected']=='True'
            feasible+=1; recovered+=c0>B
        else:
            assert not r['recalc_half_hours']; shortfalls+=1
    assert (feasible,continued_over,recovered,shortfalls)==(390,360,300,60)
    Q=rows('ablation_results/ablation_runs.csv'); Qmap={(r['scenario_id'],int(r['seed']),r['strategy']):r for r in Q}
    assert len(Q)==len(Qmap)==720
    fits={}
    for key,r in Qmap.items():
        fits[key]=validate_run(r,S[r['scenario_id']],'final_energy_kwh_day','final_hafi','allocation_half_hours','projected_total_php')
        assert int(r['offspring_proposals'])==4800
        if r['strategy']=='repair':
            xold=json.loads(Pmap[key[:2]]['allocation_half_hours']); eo,vo=eval_x(r['household'],xold)
            assert fits[key]==(vo,-eo)
    pairs=rows('ablation_results/paired_results.csv'); assert len(pairs)==len({(r['scenario_id'],r['seed']) for r in pairs})==360
    outcomes={'repair':0,'reject':0,'tie':0}
    for r in pairs:
        k=(r['scenario_id'],int(r['seed'])); a,b=Qmap[k+('repair',)],Qmap[k+('reject',)]
        assert a['initial_best_hafi']==b['initial_best_hafi']
        fa,fb=fits[k+('repair',)],fits[k+('reject',)]
        winner='repair' if fa>fb else 'reject' if fa<fb else 'tie'
        assert winner==r['fitness_winner']; outcomes[winner]+=1
        assert near(fa[0]-fb[0],r['repair_minus_rejection_hafi'])
    assert outcomes=={'repair':4,'reject':0,'tie':356}
    print('PASS: all archived original, v2 and ablation hashes match.')
    print('PASS: 360 pilot allocations; 390 feasible recalculations; 60 shortfalls; 300 recovered overruns.')
    print('PASS: 720 ablation allocations; 360 paired outcomes; repair 4, tied 356, rejection 0.')

if __name__=='__main__': main()
