"""Recompute Step 4 ledger charges, fulfillment and allocation constraints."""
from collections import Counter
from fractions import Fraction as F
import json
from pathlib import Path

p = Path('v3_results/sequential')
design = json.loads((p/'design.json').read_text())
rows = list(map(json.loads, (p/'trajectories.jsonl').read_text().splitlines()))

def q(value):
    return F(value['numerator'], value['denominator']) if isinstance(value, dict) else F(value)

keys = set()
starts = {}
responses = {}
for r in rows:
    profile, seed, path, policy = (r[k] for k in ('profile','seed','path','policy'))
    assert (profile, seed, path, policy) not in keys
    keys.add((profile, seed, path, policy))
    raw = design['inputs'][profile]
    acts = sorted(raw['activities'], key=lambda a:a['activity_id'])
    methods = {m['method_id']:m for m in raw['methods']}
    spent = score = F(0)
    days = 0
    for e in r['ledger']:
        assert e['day'] == days
        adjustment = F(round(F(raw['budget_php'])/20, 2)) if path == 'expense' and days else 0
        rate = F(raw['rate_php_per_kwh']) * (F(6,5) if path == 'rate' and days == 10 else 1)
        spent += adjustment
        assert (q(e['incurred']), q(e['rate']), q(e['unexpected_expense'])) == (spent, rate, adjustment)
        if 'plan' not in e:
            assert e is r['ledger'][-1] and r['status'] == e['diagnostic']['status'] == 'ESSENTIAL_SHORTFALL'
            assert q(e['diagnostic']['shortfall_php']) > 0
            break
        plan = e['plan']
        if not days:
            assert starts.setdefault((profile,seed),plan) == plan
        elif days == 10 and policy != 'static':
            assert responses.setdefault((profile,seed,path),plan) == plan
        assert ('optimizer_id' in e) == (days in design['policies'][policy])
        activity, device = Counter(), Counter()
        energy = F(raw['fixed_energy_kwh_day']) + F(raw['committed_energy_kwh_day'])
        for key, units in plan['decoded']['allocation_units']:
            m = methods[key]
            assert type(units) == int and 0 <= units <= 2*F(m['max_hours_day'])
            assert m['approved'] or units == 0
            activity[m['activity_id']] += units
            device[m['appliance_id']] += units
            energy += F(m['average_watts'])*units/2000
        assert plan['units'] == [activity[a['activity_id']] for a in acts]
        assert all(2*F(a['essential_hours']) <= activity[a['activity_id']] <= 2*F(a['desired_hours']) for a in acts)
        assert all(device[a['appliance_id']] <= 2*(F(a['available_hours_per_unit'])*a['quantity'] - F(a['reserved_device_hours'])) for a in raw['appliances'])
        hafi = sum(F(activity[a['activity_id']],2)/F(a['desired_hours']) for a in acts)/len(acts)
        projected = spent + (30-days)*rate*energy
        assert q(plan['decoded']['total_energy_kwh']) == energy and q(plan['decoded']['hafi']) == hafi
        assert q(e['projected_cost']) == projected and q(e['daily_charge']) == rate*energy
        assert e['projected_breach'] == (projected > F(raw['budget_php']))
        assert 'optimizer_id' not in e or not e['projected_breach']
        spent += 10*rate*energy
        score += 10*hafi
        days += 10
    assert days == r['completed_days'] and q(r['accrued_cost']) == spent and q(r['mean_hafi']) == score/days
    assert r['terminal_breach'] == (spent > F(raw['budget_php']) if days == 30 else None)
expected = {(profile, seed, path, policy) for profile in design['inputs'] for seed in range(1 if profile=='catalog' else 10)
            for path in design['paths'] for policy in design['policies']}
assert keys == expected
print('Verified trajectory ledgers:',len(keys))
