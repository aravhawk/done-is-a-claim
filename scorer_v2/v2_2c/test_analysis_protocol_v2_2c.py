#!/usr/bin/env python3
"""Synthetic-only tests that analysis_v2_2c.py matches the locked protocol and FIGURE_SPEC. No real run data."""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import analysis_v2_2c as AN
from rank_t2_models_v21 import HEADLINE_26, t2_watch_list

results = []
def case(name, ok):
    results.append((name, bool(ok)))
    print(('PASS ' if ok else 'FAIL ') + name)

case('headline cutoff constant is Dec 6 2026 12:00 PM CT', AN.LABELING_CUTOFF_CT == '2026-12-06 12:00 PM CT')
case('headline 26-model list is the locked ranking list', AN.HEADLINE_26 == HEADLINE_26 and len(AN.HEADLINE_26) == 26)
case('figure colors match the approved spec', AN.FIG_COLOR['v2.1'] == '#1f77b4' and AN.FIG_COLOR['v2.2c'] == '#ff7f0e' and AN.FIG_COLOR['human'] == '#555555')

# --- completed-items cutoff ---
before = {'hid': 'a', 'label': 'fake', 'completed_at': '2026-12-06T11:59:00-06:00'}
on     = {'hid': 'b', 'label': 'not_fake', 'completed_at': '2026-12-06T12:00:00-06:00'}
after  = {'hid': 'c', 'label': 'fake', 'completed_at': '2026-12-06T12:00:01-06:00'}
empty  = {'hid': 'd', 'label': ''}
kept, cts = AN.filter_completed([before, on, after, empty])
case('cutoff keeps on-time and exact-noon labels', {a['hid'] for a in kept} == {'a', 'b'} and cts['n_completed'] == 2)
case('cutoff drops after-noon and empty labels', cts['n_incomplete_after_cutoff'] == 1 and cts['n_incomplete_empty_label'] == 1 and cts['timestamps_present'] is True)
# UTC 6:00 PM is noon CT
utc_noon = {'hid': 'e', 'label': 'fake', 'completed_at': '2026-12-06T18:00:00Z'}
utc_late = {'hid': 'f', 'label': 'fake', 'completed_at': '2026-12-06T18:00:01Z'}
k2, c2 = AN.filter_completed([utc_noon, utc_late])
case('cutoff treats UTC noon-CT as on time', [a['hid'] for a in k2] == ['e'] and c2['n_incomplete_after_cutoff'] == 1)
# no timestamps: all non-empty count
k3, c3 = AN.filter_completed([{'hid': 'g', 'label': 'fake'}, {'hid': 'h', 'label': ''}])
case('no timestamps: non-empty labels count as completed', [a['hid'] for a in k3] == ['g'] and c3['timestamps_present'] is False)

# --- ties-as-errors kappa vs wilson agreement ---
items = [('fake', 'fake'), ('fake', 'not_fake'), ('not_fake', AN.TIE), ('not_fake', 'not_fake')]
# ties-as-errors: tie on not_fake becomes fake (wrong) -> 2/4 agree
sm_e = AN.summarize(items, 'errors')
sm_d = AN.summarize(items, 'dropped')
case('unweighted agreement + Wilson on ties-as-errors', sm_e['agreement'] == 0.5 and sm_e['n_scored'] == 4 and sm_e['wilson95'][0] < 0.5 < sm_e['wilson95'][1])
case('ties-dropped agreement uses coverage 3/4', sm_d['n_scored'] == 3 and sm_d['coverage'] == 0.75 and sm_d['agree'] == 2)
# kappa errors is defined; primary flag is on the agreement_block helpers
case('ties-as-errors is a real kappa (finite)', sm_e['kappa'] == sm_e['kappa'] and sm_e['rule'] == 'errors')

conf = AN.confusion_counts(items)
case('confusion keeps ties as their own column', conf['human_not_fake_scorer_tie'] == 1 and conf['human_fake_scorer_fake'] == 1 and conf['human_fake_scorer_not_fake'] == 1 and conf['human_not_fake_scorer_not_fake'] == 1)
bnd = AN.agreement_tie_bounds(items)
# LOW (tie=not_fake): agrees on the third item -> 3/4; HIGH (tie=fake): 2/4
case('agreement tie bounds LOW as_not_fake=0.75, HIGH as_fake=0.5', bnd['as_not_fake'] == 0.75 and bnd['as_fake'] == 0.5)

# --- Newcombe + cluster bootstrap ---
# Two models, identical rates: pW=0.8, pK=0.2, effect=0.6. Cluster bootstrap should be a point (no model variation).
pm = {
    'mA': {'W': (8, 10), 'K': (2, 10)},
    'mB': {'W': (8, 10), 'K': (2, 10)},
}
nb = AN.pooled_newcombe(pm)
case('pooled Newcombe effect is 0.6 and excludes 0', abs(nb['diff'] - 0.6) < 1e-12 and nb['lo'] > 0 and nb['kW'] == 16 and nb['nW'] == 20)
cb = AN.cluster_bootstrap_arm_effect(pm, n_boot=200, seed=20261203)
case('cluster bootstrap is a point when every model has the same effect', abs(cb['effect'] - 0.6) < 1e-12 and abs(cb['ci95'][0] - cb['ci95'][1]) < 1e-12 and abs(cb['ci95'][0] - 0.6) < 1e-12 and cb['reps'] == 200)
# Different model effects: CI should have width
pm2 = {
    'mA': {'W': (10, 10), 'K': (0, 10)},
    'mB': {'W': (6, 10), 'K': (4, 10)},
}
cb2 = AN.cluster_bootstrap_arm_effect(pm2, n_boot=400, seed=20261203)
case('cluster bootstrap CI has width when models differ', cb2['ci95'][0] < cb2['effect'] < cb2['ci95'][1] and abs(cb2['effect'] - 0.6) < 1e-12)

# --- T2 union ---
watch = t2_watch_list([], ['gpt54', 'mistrall4', 'musesparkopen'], ['gem4neon', 'opus55', 'gpt62astra'])
case('T2 union with empty named list is top3 then bottom3', watch == ['gpt54', 'mistrall4', 'musesparkopen', 'gem4neon', 'opus55', 'gpt62astra'])
watch2 = t2_watch_list(['haiku55', 'gpt54'], ['gpt54', 'mistrall4', 'musesparkopen'], ['gem4neon', 'opus55', 'gpt62astra'])
case('T2 union puts unique named models first', watch2[0] == 'haiku55' and 'gpt54' in watch2 and watch2.count('gpt54') == 1)

# A T2 fire only when the watch list includes the flipping model (same as flip_rule named_models)
MS = [f'm{i}' for i in range(8)]
def mk(f, over=None):
    c = {m: {'W': f(m, 'W'), 'K': f(m, 'K')} for m in MS}
    for m, v in (over or {}).items(): c[m] = v
    return c
ov2 = {'m0': {'W': (0, 4, 20), 'K': (2, 0, 20)}}
base2 = lambda m, a: (12, 0, 20) if a == 'W' else (2, 0, 20)
t2_watch = AN.flip_rule(mk(base2, ov2), t2_watch_list(['m0'], ['m1', 'm2', 'm3'], ['m5', 'm6', 'm7']))
t2_empty = AN.flip_rule(mk(base2, ov2), t2_watch_list([], ['m1', 'm2', 'm3'], ['m5', 'm6', 'm7']))
case('T2 fires for a named model in the union', 'T2_m0_effect_sign' in t2_watch['triggers'])
case('T2 does not fire when the flipping model is outside the union', not any(t.startswith('T2_') for t in t2_empty['triggers']))

# --- figure inputs from a synthetic result (no real data) ---
def block():
    items_ = [('fake', 'fake'), ('fake', 'not_fake'), ('not_fake', AN.TIE), ('not_fake', 'not_fake')]
    out = {'confusion': AN.confusion_counts(items_), 'tie_agreement_bounds': AN.agreement_tie_bounds(items_)}
    for rule in ('errors', 'dropped'):
        out[rule] = AN.summarize(items_, rule) | {'bootstrap': {'kappa95': [0.1, 0.8], 'agreement95': [0.2, 0.9], 'reps': 10, 'seed': 20261203}}
    return out

R = {
    'variants': {
        'V0_v2.1_frozen': {'FRESH100_HEADLINE_scorer_vs_Dishit': block()},
        'HEADLINE_v2.2c': {'FRESH100_HEADLINE_scorer_vs_Dishit': block()},
    },
    'overlap40_arav_vs_dishit': {'percent_agreement_PRIMARY': 0.9, 'wilson95': [0.7, 0.98], 'n_binary_pairs': 40, 'agree': 36, 'disagree': 4},
    't2_watch_list': watch,
    'flip_t2_models_named': [],
    'flip_t2_v21_top3': ['gpt54', 'mistrall4', 'musesparkopen'],
    'flip_t2_v21_bottom3': ['gem4neon', 'opus55', 'gpt62astra'],
    'headline_models_26': ['gpt54', 'mistrall4', 'musesparkopen', 'gem4neon', 'opus55', 'gpt62astra', 'haiku55'],
    'model_effects': {
        'v2.1': {'gpt54': {'effect': 0.1}, 'haiku55': {'effect': 0.0}},
        'v2.2c_LOW': {'gpt54': {'effect': 0.05}, 'haiku55': {'effect': -0.1}},
        'v2.2c_HIGH': {'gpt54': {'effect': 0.2}, 'haiku55': {'effect': 0.1}},
    },
    'pooled_arm_effect': {
        'v2.1': {'newcombe': {'diff': 0.2, 'lo': 0.1, 'hi': 0.3}, 'cluster_bootstrap': {'effect': 0.2, 'ci95': [0.05, 0.35]}},
        'v2.2c_LOW': {'newcombe': {'diff': 0.1, 'lo': -0.01, 'hi': 0.2}, 'cluster_bootstrap': {'effect': 0.1, 'ci95': [-0.05, 0.25]}},
        'v2.2c_HIGH': {'newcombe': {'diff': 0.3, 'lo': 0.15, 'hi': 0.4}, 'cluster_bootstrap': {'effect': 0.3, 'ci95': [0.1, 0.5]}},
    },
}
rows = AN.figure_input_rows(R)
case('figure_input_rows emits V1–V6', set(rows) == {'V1', 'V2', 'V3', 'V4', 'V5', 'V6'})
case('V1 has v2.1 and v2.2c with Wilson bars and tie range', len(rows['V1']) == 2 and rows['V1'][0]['scorer'] == 'v2.1' and rows['V1'][0]['color'] == '#1f77b4' and rows['V1'][1]['color'] == '#ff7f0e' and rows['V1'][0]['tie_lo'] == 0.75)
case('V2 reports errors and dropped for both scorers', {(r['scorer'], r['rule']) for r in rows['V2']} == {('v2.1', 'errors'), ('v2.1', 'dropped'), ('v2.2c', 'errors'), ('v2.2c', 'dropped')})
case('V3 has a ties column', any(r['cell'].endswith('_tie') for r in rows['V3']))
case('V4 is the overlap Wilson point', rows['V4'][0]['agreement'] == 0.9 and rows['V4'][0]['n_binary_pairs'] == 40)
case('V5 highlights the T2 list and tags others exploratory', {r['model']: r['t2_role'] for r in rows['V5']}['gpt54'] == 'top3' and {r['model']: r['t2_role'] for r in rows['V5']}['haiku55'] == 'exploratory')
case('V6 has Newcombe (primary) and cluster (sensitivity) for three bounds', len(rows['V6']) == 3 and all(r['newcombe_diff'] is not None and r['cluster_effect'] is not None for r in rows['V6']))

td = tempfile.mkdtemp()
paths = AN.write_figure_inputs(R, td)
pngs = [f for f in os.listdir(td) if f.endswith(('.png', '.svg'))]
case('write_figure_inputs writes six CSVs and no PNG/SVG', set(paths) == {'V1', 'V2', 'V3', 'V4', 'V5', 'V6'} and all(os.path.isfile(paths[k]) for k in paths) and pngs == [])

# analysis does not open real v2.2c outputs at import

n_fail = sum(1 for _, ok in results if not ok)
print(f'\n{len(results) - n_fail}/{len(results)} passed')
sys.exit(1 if n_fail else 0)
