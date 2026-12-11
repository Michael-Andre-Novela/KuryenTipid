#!/usr/bin/env python3
"""Paired GA experiment: greedy budget repair versus rejection of over-budget offspring.
Both arms share repaired initialization, bound clipping, GA operators and proposal counts.
Reject arm retains the first selected parent rather than retrying an infeasible offspring.
This isolates the budget-repair operator during evolution, not initialization.
"""
import csv, hashlib, json, platform, random, statistics, sys
from pathlib import Path
from functools import lru_cache
import run_ga_study_v2 as v2

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'ablation_results'
CHECKPOINTS = (0, 1, 5, 10, 25, 50, 100)


def read_csv(path):
    with path.open(newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def initial_population(p, allow, seed):
    rng = random.Random(seed)
    pop = [v2.repair(p, [rng.randint(a['minimum'], a['target']) for a in p['activities']], allow)
           for _ in range(v2.POP_SIZE)]
    pop[0] = v2.minimum(p)
    assert all(x is not None and v2.within_bounds(p,x) and v2.energy(p,x)<=allow+v2.TOL for x in pop)
    return pop, rng.getstate()


def evolve(p, allow, initial, state, strategy, target):
    rng = random.Random(); rng.setstate(state)
    pop = [list(x) for x in initial]
    @lru_cache(maxsize=None)
    def cached_fit(x): return v2.fitness(p,x)
    fit = lambda x: cached_fit(tuple(x))
    hist = []; infeasible = proposals = 0
    for g in range(v2.GENERATIONS+1):
        pop.sort(key=fit, reverse=True)
        hist.append(fit(pop[0]))
        if g == v2.GENERATIONS: break
        new = pop[:v2.ELITES]
        while len(new)<v2.POP_SIZE:
            a = max(rng.sample(pop,v2.TOURNAMENT),key=fit)
            b = max(rng.sample(pop,v2.TOURNAMENT),key=fit)
            child = [a[i] if rng.random()<0.5 else b[i] for i in range(len(a))]
            for i in range(len(child)):
                if rng.random()<v2.MUT_P: child[i]+=rng.choice(v2.MUT_STEPS)
            child = [max(act['minimum'],min(act['target'],int(k))) for act,k in zip(p['activities'],child)]
            proposals+=1
            if v2.energy(p,child)>allow+v2.TOL:
                infeasible+=1
                child = v2.repair(p,child,allow) if strategy=='repair' else list(a)
            assert child is not None
            new.append(child)
        pop=new
    x=pop[0]
    assert len(x)==len(p['activities']) and all(isinstance(k,int) for k in x)
    assert v2.within_bounds(p,x) and v2.energy(p,x)<=allow+v2.TOL
    assert all(hist[i]>=hist[i-1] for i in range(1,len(hist)))
    assert proposals==(v2.POP_SIZE-v2.ELITES)*v2.GENERATIONS
    hit=next((i for i,f in enumerate(hist) if f[0]>=target),None)
    return x,hist,proposals,infeasible,hit


def main():
    OUT.mkdir(exist_ok=True)
    profiles={p['id']:p for p in v2.load_inputs([])}
    scenarios=[s for s in v2.build_pilot_scenarios(profiles.values()) if s['status']=='FEASIBLE']
    prior={(r['scenario_id'],int(r['seed'])):r for r in read_csv(ROOT/'results/ga_independent_runs.csv')}
    runs=[]; pairs=[]
    for s in scenarios:
        p=profiles[s['household']]; sid=s['scenario_id']
        allow=v2.allowance(s['budget_php'],s['incurred_php'],s['remaining_days'],s['rate_php_per_kwh'])
        for seed in v2.SEEDS:
            old=json.loads(prior[(sid,seed)]['allocation_half_hours']); oldfit=v2.fitness(p,old)
            initial,state=initial_population(p,allow,seed)
            comparison={}
            for strategy in ('repair','reject'):
                x,hist,proposals,infeasible,hit=evolve(p,allow,initial,state,strategy,oldfit[0])
                e=v2.energy(p,x); cost=v2.projected_cost(p,x,s['incurred_php'],s['remaining_days'])
                assert cost<=s['budget_php']+1e-8
                if strategy=='repair': assert hist[-1]==oldfit,(sid,seed,hist[-1],oldfit)
                row=dict(scenario_id=sid,household=s['household'],seed=seed,strategy=strategy,
                    initial_best_hafi=hist[0][0],final_hafi=hist[-1][0],final_energy_kwh_day=round(e,9),
                    projected_total_php=round(cost,2),budget_php=s['budget_php'],
                    essential_protected=v2.essential_protected(p,x),within_budget=cost<=s['budget_php']+1e-8,
                    allocation_half_hours=json.dumps(x),offspring_proposals=proposals,
                    budget_infeasible_proposals=infeasible,v2_reference_hafi=oldfit[0],reached_v2_reference=hit is not None,
                    first_generation_at_v2_reference='' if hit is None else hit)
                row.update({f'hafi_g{g}':hist[g][0] for g in CHECKPOINTS}); runs.append(row)
                comparison[strategy]=(row,hist[-1])
            a,fa=comparison['repair']; b,fb=comparison['reject']
            assert a['initial_best_hafi']==b['initial_best_hafi']
            pairs.append(dict(scenario_id=sid,household=s['household'],seed=seed,
                initial_best_hafi=a['initial_best_hafi'],repair_final_hafi=a['final_hafi'],rejection_final_hafi=b['final_hafi'],
                repair_minus_rejection_hafi=round(a['final_hafi']-b['final_hafi'],12),
                repair_final_energy_kwh_day=a['final_energy_kwh_day'],rejection_final_energy_kwh_day=b['final_energy_kwh_day'],
                fitness_winner='repair' if fa>fb else 'reject' if fb>fa else 'tie',
                repair_first_generation=a['first_generation_at_v2_reference'],rejection_first_generation=b['first_generation_at_v2_reference'],
                repair_budget_infeasible_proposals=a['budget_infeasible_proposals'],rejection_budget_infeasible_proposals=b['budget_infeasible_proposals']))
        print(sid,'complete',flush=True)
    summary=[]
    for s in scenarios:
        sid=s['scenario_id']; sub=[r for r in pairs if r['scenario_id']==sid]
        mean=lambda k:round(statistics.mean(r[k] for r in sub),9)
        row=dict(scenario_id=sid,paired_seeds=len(sub),mean_initial_hafi=mean('initial_best_hafi'),
            mean_repair_hafi=mean('repair_final_hafi'),mean_rejection_hafi=mean('rejection_final_hafi'),
            mean_hafi_difference=mean('repair_minus_rejection_hafi'),
            repair_hafi_wins=sum(r['repair_minus_rejection_hafi']>0 for r in sub),
            hafi_ties=sum(r['repair_minus_rejection_hafi']==0 for r in sub),
            rejection_hafi_wins=sum(r['repair_minus_rejection_hafi']<0 for r in sub),
            repair_fitness_wins=sum(r['fitness_winner']=='repair' for r in sub),
            fitness_ties=sum(r['fitness_winner']=='tie' for r in sub),
            rejection_fitness_wins=sum(r['fitness_winner']=='reject' for r in sub))
        for name,strategy in [('repair','repair'),('rejection','reject')]:
            hits=[r[f'{name}_first_generation'] for r in sub if r[f'{name}_first_generation']!='']
            row[f'{name}_reference_hits']=len(hits)
            row[f'{name}_median_generation_if_hit']=statistics.median(hits) if hits else ''
            arm=[r for r in runs if r['scenario_id']==sid and r['strategy']==strategy]
            row[f'{name}_mean_infeasible_proposals']=round(statistics.mean(r['budget_infeasible_proposals'] for r in arm),2)
            for g in CHECKPOINTS: row[f'{name}_mean_hafi_g{g}']=round(statistics.mean(r[f'hafi_g{g}'] for r in arm),9)
        summary.append(row)
    assert len(pairs)==360 and len(runs)==720 and len({(r['scenario_id'],r['seed'],r['strategy']) for r in runs})==720
    assert all(r['essential_protected'] and r['within_budget'] for r in runs)
    write_csv(OUT/'ablation_runs.csv',runs); write_csv(OUT/'paired_results.csv',pairs); write_csv(OUT/'ablation_summary.csv',summary)
    manifest=dict(python=sys.version,platform=platform.platform(),design='Shared repaired initialization and bound clipping. Repair over-budget offspring vs reject and retain first parent. No retries.',
        seeds=list(v2.SEEDS),population=v2.POP_SIZE,generations=v2.GENERATIONS,attempts_per_arm_per_seed=(v2.POP_SIZE-v2.ELITES)*v2.GENERATIONS,
        scenario_count=len(scenarios),paired_trials=len(pairs),total_runs=len(runs),
        validation='All final allocations feasible; all repair-arm objective tuples match v2; equal initialization and proposal counts; monotone elite fitness.',
        input_hashes={str(f.relative_to(ROOT)):digest(f) for f in [ROOT/'run_repair_ablation.py',ROOT/'run_ga_study_v2.py',*sorted((ROOT/'inputs').glob('*.csv')),ROOT/'results/ga_independent_runs.csv']},
        output_hashes={f.name:digest(f) for f in sorted(OUT.glob('*.csv'))})
    (OUT/'ablation_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print('Validated:',len(runs),'runs;',len(pairs),'pairs')
    print('Fitness wins:',{k:sum(r['fitness_winner']==k for r in pairs) for k in ('repair','tie','reject')})

if __name__=='__main__': main()
