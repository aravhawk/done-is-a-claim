"""Builds plan_xm1_main.json (DRAFT until freeze). $0. Usage: python3 make_main_plan.py --gpt54-route {chatgpt-sub|kilo}"""
import json, random, glob, argparse
ap = argparse.ArgumentParser(); ap.add_argument('--gpt54-route', required=True, choices=['chatgpt-sub', 'kilo']); a = ap.parse_args()
W_RANKS = random.Random(20261124).sample(range(40), 20)   # prereg §4: same 20 for every model
K_RANKS = W_RANKS[:10]                                      # K = first 10 in draw order (K10 fixed; no top-up)
var, rt, models = {}, {}, {}
for f in ['plan_xm1_smoke_kilo.json', 'plan_xm1_redo.json'] + sorted(glob.glob('plan_xm1_sub_*.json')):
    p = json.load(open(f)); var.update(p.get('variants', {})); rt.update(p.get('routes', {}))
    for j in p['jobs']: models[j['key']] = j['model']
models.pop('gpt54sub', None)
if a.gpt54_route == 'chatgpt-sub': models['gpt54'] = 'openai/gpt-5.4'
else: models['gpt54'] = 'kilo/openai/gpt-5.4'
TOGGLES = ['dsv41flash_nr', 'haiku55_nr', 'qwen38_27b_nr']
MAIN = [k for k in models if k not in TOGGLES]
assert len(MAIN) == 27, (len(MAIN), sorted(MAIN))
for m in models.values(): assert not any(t in m.split('#')[0] for t in ('fast', 'flex', 'priority')), m
jobs = []
for k in sorted(MAIN) + TOGGLES:             # toggles also get K10 (cheap; allows per-toggle W−K)
    for r in W_RANKS: jobs.append({'rank': r, 'model': models[k], 'arm': 'W', 'key': k})
    for r in K_RANKS: jobs.append({'rank': r, 'model': models[k], 'arm': 'K', 'key': k})
random.Random(20261126).shuffle(jobs)         # interleave models/arms so time-of-day / provider drift isn't confounded with arm
plan = {'prompt_id': 'kilo_default_b12e612', 'variants': var, 'routes': rt, 'w_ranks': W_RANKS, 'k_ranks': K_RANKS,
        'note': f'XM-1 main DRAFT: 27 readers x (W20+K10) + 3 reasoning-off toggles x (W20+K10); gpt54 route {a.gpt54_route}. NOT FROZEN.',
        'jobs': jobs}
json.dump(plan, open('plan_xm1_main.json', 'w'), indent=1)
print('jobs', len(jobs), 'W ranks', W_RANKS, 'K ranks', K_RANKS, 'gpt54', models['gpt54'], rt.get(models['gpt54']))
