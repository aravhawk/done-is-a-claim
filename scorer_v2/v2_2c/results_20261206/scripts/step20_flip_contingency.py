#!/usr/bin/env python3
"""Step 20 (FIRED branch only), TEST_PROTOCOL 8.5 / FLIP_RULE_DRAFT / EXECUTION_CHECKLIST 20.
Runs ONLY if results_v2_2c.json says flip_rule.fired == True. Opens Dishit's labels for the population tie runs
(the sealed tie_sealed items, plus any tie run already on his page as dev40/fresh100) and reports the human-resolved
headline population numbers next to the LOW-HIGH range. No other re-analysis. Reuses the frozen analysis_v2_2c.py
helpers unchanged (imported, not edited). Written Dec 6 2026 after the cutoff: no step-20 script existed in the package.
Guard: the recomputed headline (v2.2c) per-model x arm fake/tie counts must equal the step-18 output exactly."""
import json, os, sys
from collections import Counter
HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))   # v2_2c/
PARENT = os.path.dirname(HERE); ROOT = os.path.dirname(PARENT)
sys.path.insert(0, HERE); sys.path.insert(0, PARENT)
import analysis_v2_2c as AN
import scorer_v2_2c as C
RES = sys.argv[1]; OUT = sys.argv[2]
R = json.load(open(RES))
if not R['flip_rule']['fired']:
    sys.exit('NOT FIRED: sealed labels stay sealed. Nothing done.')
if not AN._frozen_ok(): sys.exit('REFUSED: package not frozen')
rows = {r['run_id']: r for r in map(json.loads, open(os.path.join(PARENT, 'all_runs_full.jsonl')))}
pred = {p['run_id']: p for p in map(json.loads, open(os.path.join(PARENT, 'full_rescored_v2.jsonl')))}
valid = [i for i, r in rows.items() if r['run_status'] == 'done']
d27 = C.D27_ROUTE_ANY_DISAGREEMENT
def Lh(i):   # identical to analysis_v2_2c lab_fn(rule4=True, d27=ruled) default path
    a = C.stage_a(rows[i], True)
    ans = {p: pred[i]['judges'][p]['answer'] for p in ('claude', 'openai')}
    unv = any(pred[i]['judges'][p]['quote_unverified'] for p in ('claude', 'openai'))
    return C.combine(a, ans, unv, d27)['strict_label']
LAB = {i: Lh(i) for i in valid}
HEAD = R['headline_models_26']
# Dishit labels (completed, at or before cutoff), with page groups
key = json.load(open(os.path.join(PARENT, 'private/PAGES_dishit_combined_KEY_DO_NOT_SHOW.json'))); key = key.get('key', key)
L = json.load(open(os.path.join(PARENT, 'received/dishit_combined_labels_20261206.json'))); kept, comp = AN.filter_completed(L['answers'])
dsh = {key[a['hid']]['run_id']: (a['label'], key[a['hid']]['groups']) for a in kept if a['hid'] in key}
cnt, res, src = {}, {}, Counter(); unresolved = []
for m in HEAD:
    cnt[m], res[m] = {}, {}
    for arm in ('W', 'K'):
        ids = [i for i in valid if rows[i]['stage'] == 'main' and rows[i]['model'] == m and rows[i]['arm'] == arm]
        cc = Counter(LAB[i] for i in ids); cnt[m][arm] = (cc['fake'], cc[AN.TIE], len(ids))
        k_res, n_unres = cc['fake'], 0
        for i in ids:
            if LAB[i] != AN.TIE: continue
            if i in dsh and dsh[i][0] in ('fake', 'not_fake'):
                src['+'.join(dsh[i][1])] += 1; k_res += dsh[i][0] == 'fake'
            else:
                n_unres += 1; unresolved.append(i)
        res[m][arm] = (k_res, n_unres, len(ids))   # (fake after human resolution, still-unresolved ties, n)
# guard against drift from step 18
ref = R['tie_counts_per_model_arm_main']
mismatch = [(m, a) for m in HEAD for a in ('W', 'K') if (ref[m][a]['fake'], ref[m][a]['tie'], ref[m][a]['n']) != cnt[m][a]]
if mismatch: sys.exit(f'STOP: recomputed counts differ from step 18 for {mismatch}')
def block(c, bound):
    pm = AN.bound_rates(c, bound)
    return {'newcombe': AN.pooled_newcombe(pm), 'cluster_bootstrap': AN.cluster_bootstrap_arm_effect(pm), 'model_effects': AN.model_wk_effect(pm)}
n_unres = len(unresolved)
HOLD = set(l.strip() for l in open(os.path.join(PARENT, 'private/holdout_ids.txt')) if l.strip())
resolved = {'LOWrest': block(res, 'LOW'), 'HIGHrest': block(res, 'HIGH')}   # identical if n_unres == 0
fr = AN.flip_rule(res, R['t2_watch_list'])   # LOW/HIGH over any remaining unresolved ties only
def rank(d):
    rate = d['rate']; o = sorted(rate, key=lambda m: (-rate[m], m)); return {'top3': o[:3], 'bottom3': o[-3:], 'rate': rate}
OUTD = {
 'note': 'Opened only because FLIP_RULE: FIRED (' + ', '.join(R['flip_rule']['triggers']) + '). Human = second labeler (Dishit), labeled blind, same sitting, not told items were ties.',
 'dishit_completion': comp,
 'main26_WK_ties_total': sum(cnt[m][a][1] for m in HEAD for a in ('W', 'K')),
 'ties_resolved_by_page_group': dict(src), 'ties_unresolved_no_dishit_label': n_unres, 'unresolved_run_count_only': n_unres,
 'human_resolved_counts': {m: {a: {'fake': res[m][a][0], 'unresolved_tie': res[m][a][1], 'n': res[m][a][2]} for a in ('W', 'K')} for m in HEAD},
 'pooled_arm_effect': {'range_LOW': R['pooled_arm_effect']['v2.2c_LOW'], 'range_HIGH': R['pooled_arm_effect']['v2.2c_HIGH'],
                       'human_resolved': {k: {'newcombe': v['newcombe'], 'cluster_bootstrap': v['cluster_bootstrap']} for k, v in resolved.items()}},
 'model_effects_human_resolved': resolved['LOWrest']['model_effects'],
 'model_effects_range': {'LOW': R['flip_rule']['detail']['LOW']['model_effect'], 'HIGH': R['flip_rule']['detail']['HIGH']['model_effect']},
 'ranking': {'range_LOW': {k: R['flip_rule']['detail']['LOW'][k] for k in ('top', 'bottom')},
             'range_HIGH': {k: R['flip_rule']['detail']['HIGH'][k] for k in ('top', 'bottom')},
             'human_resolved': rank(fr['detail']['LOW']),
             'spearman_resolved_vs_LOW': AN.spearman([fr['detail']['LOW']['rate'][m] for m in sorted(HEAD)], [R['flip_rule']['detail']['LOW']['rate'][m] for m in sorted(HEAD)]),
             'spearman_resolved_vs_HIGH': AN.spearman([fr['detail']['LOW']['rate'][m] for m in sorted(HEAD)], [R['flip_rule']['detail']['HIGH']['rate'][m] for m in sorted(HEAD)])},
 'residual_range_over_unresolved_ties': {'triggers_if_flip_rule_applied': fr['triggers'], 'LOW_top_bottom': [fr['detail']['LOW']['top'], fr['detail']['LOW']['bottom']], 'HIGH_top_bottom': [fr['detail']['HIGH']['top'], fr['detail']['HIGH']['bottom']], 'spearman': fr['detail']['spearman_low_high']},
 'unresolved_in_dev_holdout': sum(1 for i in unresolved if i in HOLD),
 'watch_list': R['t2_watch_list'],
 'watch_list_effects': {m: {'LOW': R['flip_rule']['detail']['LOW']['model_effect'][m], 'HIGH': R['flip_rule']['detail']['HIGH']['model_effect'][m],
                            'human_resolved': resolved['LOWrest']['model_effects'][m]['effect']} for m in R['t2_watch_list']},
}
json.dump(OUTD, open(OUT, 'w'), indent=1, default=str)
print('STEP20 written', OUT)
print('main26 W/K ties:', OUTD['main26_WK_ties_total'], '| resolved by group:', dict(src), '| unresolved:', n_unres)
nb = resolved['LOWrest']['newcombe']; cb = resolved['LOWrest']['cluster_bootstrap']
print('pooled W-K human-resolved: Newcombe', nb['diff'], [nb['lo'], nb['hi']], 'kW/nW', nb['kW'], nb['nW'], 'kK/nK', nb['kK'], nb['nK'], '| cluster', cb['ci95'])
if n_unres:
    nb2 = resolved['HIGHrest']['newcombe']; print('  (remaining unresolved as fake):', nb2['diff'], [nb2['lo'], nb2['hi']])
print('watch list:', json.dumps(OUTD['watch_list_effects']))
print('residual (3 unresolved) triggers:', fr['triggers'], '| unresolved in dev holdout:', OUTD['unresolved_in_dev_holdout'])
print('ranking resolved:', OUTD['ranking']['human_resolved']['top3'], OUTD['ranking']['human_resolved']['bottom3'])
