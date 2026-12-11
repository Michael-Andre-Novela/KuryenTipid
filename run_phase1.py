#!/usr/bin/env python3
"""Additional gap-validation experiments using the frozen GA. --verify checks the
archive with exact rational arithmetic without rerunning the stochastic search.
Trial records group identical allocations by a seed bitmask (bit s = seed s).
"""
import csv, hashlib, json, platform, sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from statistics import mean
import run_ga_study_v2 as ga

ROOT = Path(__file__).resolve().parent
OUT = ROOT/'phase1_results'
SEEDS = range(30)
OVER = (0, 10, 20)
RATE = (-20, 0, 20)
SHIFT = (-1, 0, 1, 2, 3)
INPUTS = ['inputs/households.csv','inputs/activity_methods.csv','results/scenarios.csv',
          'results/ga_independent_runs.csv','results/midcycle_runs.csv',
          'rate_results/rate_runs.csv','run_ga_study_v2.py','run_phase1.py']

def rows(path):
    with (ROOT/path).open(newline='',encoding='utf-8') as f: return list(csv.DictReader(f))
def sha(path): return hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
def alloc(r,key): return json.loads(r[key]) if r[key] else None
H = {r['household_id']:r for r in rows(INPUTS[0])}
A = defaultdict(list)
for r in rows(INPUTS[1]):
    if r['assumed_avg_watts'].strip():
        A[r['household_id']].append((r['activity_id'], F(r['assumed_avg_watts'])/2000,
                                    int(2*F(r['essential_min_hours_day'])), int(2*F(r['desired_hours_day']))))
SC = {r['scenario_id']:r for r in rows(INPUTS[2])}
P = {(r['scenario_id'],int(r['seed'])):alloc(r,'allocation_half_hours') for r in rows(INPUTS[3])}
M = {(r['household'],int(r['seed']),int(100*F(r['overrun_fraction']))):r for r in rows(INPUTS[4])}
R = {(r['household'],int(r['seed']),int(r['rate_change_pct'])):r for r in rows(INPUTS[5])}
PROFILES = {p['id']:p for p in ga.load_inputs([])}

def bounds(h,shift=0):
    return tuple(L+2*shift*(name=='cooling') for name,_,L,_ in A[h]),tuple(T for _,_,_,T in A[h])
def fitness(h,x):
    return (sum(F(k,T) for k,(_,_,_,T) in zip(x,A[h]))/len(A[h]),
            -(F(H[h]['fixed_energy_kwh_per_day'])+sum(k*w for k,(_,w,_,_) in zip(x,A[h]))))
def energy(h,x): return -fitness(h,x)[1]
def proportional(h,allow):
    """Common optional-duration fraction, floor to grid; fill residual budget by
    lowest optional completion ratio, then lowest energy, then CSV order."""
    lo,hi=bounds(h); em,ed=energy(h,lo),energy(h,hi)
    if allow<em: return None
    q=min(F(1),(allow-em)/(ed-em)) if ed>em else F(1)
    x=[L+int(q*(T-L)) for L,T in zip(lo,hi)]
    while True:
        e=energy(h,x)
        can=[i for i,(_,w,_,_) in enumerate(A[h]) if x[i]<hi[i] and e+w<=allow]
        if not can: return x
        i=min(can,key=lambda i:(F(x[i]-lo[i],hi[i]-lo[i]),A[h][i][1],i))
        x[i]+=1

def cases():
    for sid in SC:
        yield ('ration',sid,0,0,0)
        if sid.endswith(('moderate_constraint','tight_constraint')):
            for shift in SHIFT: yield ('minimum',sid,0,0,shift)
        if sid.endswith('moderate_constraint'):
            for over,rate in product(OVER,RATE): yield ('joint',sid,over,rate,0)
def seeds(case): return (-1,) if case[0]=='ration' and SC[case[1]]['status']!='FEASIBLE' else SEEDS

def params(case,seed):
    kind,sid,over,rate,shift=case; s=SC[sid]; h=s['household']
    B,Ca,D,r=F(s['budget_php']),F(s['incurred_php']),int(s['remaining_days']),F(s['rate_php_per_kwh'])
    old=P.get((sid,seed)); control=None
    if kind=='joint':
        D=15; Ca=round(D*r*energy(h,old)*(1+F(over,100)),2); r*=1+F(rate,100)
        if rate==0: control=M[h,seed,over]
        elif over==0: control=R[h,seed,rate]
        if control is not None: assert Ca==F(control['incurred_php'])
    return h,B,Ca,D,r,old,control

def solve(task):
    case,seed=task; kind,sid,over,rate,shift=case
    h,B,Ca,D,r,old,control=params(case,seed); lo,hi=bounds(h,shift); allow=(B-Ca)/(D*r)
    if kind=='ration' or (kind=='minimum' and shift==0): x=old
    elif control is not None: x=alloc(control,'recalc_half_hours')
    elif energy(h,lo)>allow: x=None
    else:
        p=dict(PROFILES[h],rate=float(r),activities=[dict(a,minimum=L) for a,L in zip(PROFILES[h]['activities'],lo)])
        result=ga.ga_run(p,float(allow),seed+(ga.MID_SEED_OFFSET if kind=='joint' else 0))
        assert result is not None
        x=result['best']
    return case,seed,x

def run():
    grouped=defaultdict(Counter)
    with ProcessPoolExecutor(max_workers=4) as pool:
        for case,seed,x in pool.map(solve,[(c,s) for c in cases() for s in seeds(c)],chunksize=8):
            grouped[case][None if x is None else tuple(x)] |= 1<<max(seed,0)
    OUT.mkdir(exist_ok=True)
    with (OUT/'allocations.jsonl').open('w',encoding='utf-8',newline='\n') as f:
        for case in cases():
            f.write(json.dumps([*case,[[mask,x] for x,mask in grouped[case].items()]],separators=(',',':'))+'\n')

def verify():
    data=[json.loads(s) for s in (OUT/'allocations.jsonl').read_text().splitlines()]
    assert [tuple(r[:5]) for r in data]==list(cases())
    options={}; opt={}; totals=defaultdict(Counter); report=[]
    for *case,groups in data:
        case=tuple(case); kind,sid,over,rate,shift=case; h=SC[sid]['household']; lo,hi=bounds(h,shift)
        assert all(0<=L<=T for L,T in zip(lo,hi))
        if (h,shift) not in options:
            options[h,shift]=sorted((fitness(h,x) for x in product(*(range(L,T+1) for L,T in zip(lo,hi)))),reverse=True)
        expected=set(seeds(case)); seen=set(); counts=Counter(); measures=defaultdict(list)
        def metrics(x): return min(F(v,T) for v,T in zip(x,hi)),min((F(v-L,T-L) for v,L,T in zip(x,lo,hi) if T>L),default=F(1))
        for mask,x in groups:
            assert type(mask) is int and 0<mask<2**30
            for i in SEEDS:
                if not mask&(1<<i): continue
                seed=-1 if expected=={-1} else i
                assert seed in expected and seed not in seen; seen.add(seed)
                h,B,Ca,D,r,old,control=params(case,seed); allow=(B-Ca)/(D*r)
                short=max(F(0),Ca+D*r*energy(h,lo)-B); measures['shortfall'].append(short)
                if kind=='joint':
                    if control is not None: assert x==alloc(control,'recalc_half_hours'); counts['reused_axis']+=1
                    else: counts['new_cases']+=1
                    measures['initial_hafi'].append(fitness(h,old)[0])
                    if Ca+D*r*energy(h,old)>B:
                        counts['violations']+=1; counts['recovered']+=x is not None
                elif kind=='minimum':
                    if shift==0: assert x==old; counts['reused_control']+=1
                    else: counts['new_cases']+=1
                else: assert x==old
                key=h,shift,allow
                if key not in opt: opt[key]=next((f for f in options[h,shift] if -f[1]<=allow),None)
                if x is None:
                    assert short>0 and opt[key] is None
                    if kind=='ration': assert proportional(h,allow) is None
                    counts['shortfalls']+=1; continue
                assert short==0 and len(x)==len(lo) and all(type(v) is int and L<=v<=T for v,L,T in zip(x,lo,hi))
                f=fitness(h,x); assert -f[1]<=allow
                counts['feasible']+=1; counts['optimal']+=f==opt[key]
                counts['new_ga_runs']+=(kind=='joint' and control is None) or (kind=='minimum' and shift!=0)
                measures['hafi'].append(f[0]); measures['cost'].append(Ca-D*r*f[1]); measures['optimality_gap'].append(opt[key][0]-f[0])
                if kind=='ration':
                    y=proportional(h,allow); assert all(L<=v<=T for v,L,T in zip(y,lo,hi)) and energy(h,y)<=allow
                    b=fitness(h,y); m1,m2=metrics(x); n1,n2=metrics(y)
                    for name,v in [('baseline_hafi',b[0]),('hafi_gain',f[0]-b[0]),('ga_min',m1),('baseline_min',n1),('ga_optional_min',m2),('baseline_optional_min',n2)]: measures[name].append(v)
                    counts['hafi_wins']+=f[0]>b[0]; counts['hafi_ties']+=f[0]==b[0]; counts['hafi_losses']+=f[0]<b[0]
                    counts['baseline_higher_min']+=n1>m1; counts['baseline_higher_optional_min']+=n2>m2
        assert seen==expected
        totals[kind].update(counts)
        report.append(dict(experiment=kind,scenario=sid,overrun_pct=over,rate_change_pct=rate,cooling_shift_hours=shift,trials=len(expected),**{k:counts[k] for k in ('feasible','shortfalls','optimal','violations','recovered','reused_axis','reused_control','new_cases','new_ga_runs','hafi_wins','hafi_ties','hafi_losses','baseline_higher_min','baseline_higher_optional_min')},**{k:round(float(mean(measures[k])),9) if measures[k] else '' for k in ('hafi','cost','shortfall','initial_hafi','optimality_gap','baseline_hafi','hafi_gain','ga_min','baseline_min','ga_optional_min','baseline_optional_min')}))
    return report,{k:dict(v) for k,v in totals.items()}

def main():
    verify_only='--verify' in sys.argv
    if verify_only:
        m=json.loads((OUT/'manifest.json').read_text())
        for p,h in (m['input_hashes']|m['output_hashes']).items(): assert sha(p)==h,p
    else: run()
    report,counts=verify()
    if verify_only:
        assert counts==m['counts'] and rows('phase1_results/summary.csv')==[{k:str(v) for k,v in r.items()} for r in report]
    else:
        with (OUT/'summary.csv').open('w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=list(report[0])); w.writeheader(); w.writerows(report)
        m=dict(python=platform.python_version(),overruns_pct=OVER,rate_changes_pct=RATE,minimum_shifts_hours=SHIFT,counts=counts,input_hashes={p:sha(p) for p in INPUTS},output_hashes={p:sha(p) for p in ('phase1_results/allocations.jsonl','phase1_results/summary.csv')})
        (OUT/'manifest.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
    print('PASS:',json.dumps(counts,sort_keys=True))
if __name__=='__main__': main()
