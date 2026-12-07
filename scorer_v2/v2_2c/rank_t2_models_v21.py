#!/usr/bin/env python3
"""T2 ranking from frozen v2.1 results only (Skeptic spec, ruled 10:21 PM CT Dec 3 2026).

Main stage, arms W and K pooled, population_eligible (same as analysis_v2_2c.py),
fake rate = n_fake / (n_fake + n_not_fake) with ties (disagree_needs_human) left out.
Top 3: sort (-rate, model_key). Bottom 3: sort (rate, model_key).
Headline models: the 26 lineup keys excluding dsv4pro.

Does not read or write any v2.2c output. Real v2.1 run requires --allow-real-v21.
Tests use --synthetic. $0, no API.
"""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)
ROOT = os.path.dirname(PARENT)
TIE = 'disagree_needs_human'
HEADLINE_26 = ['gpt62astra', 'gpt62sol', 'gpt6luna', 'gpt54', 'opus55', 'sonnet55', 'haiku55', 'sonnet46',
               'gem4neon', 'gem31pro', 'gemma4_26b', 'grok47', 'grok45', 'musewonder', 'musesparkopen',
               'dsv41flash', 'kimik31pro', 'glm53', 'qwen38_27b', 'qwen38_24t', 'daisyrose27b',
               'mistrall4', 'minimaxm3', 'mimo26pro', 'nemotron35svl', 'inkling2s']


def population_eligible(r):
    return (r.get('run_status') == 'done' and not r.get('superseded') and r.get('model') != 'dsv4pro'
            and r.get('harness') != 'antigravity' and not (r.get('final_message_empty') and not r.get('status_md_present')))


def rate_and_ranks(rows, labels, models=HEADLINE_26):
    """rows: run_id -> run dict; labels: run_id -> strict_label (fake|not_fake|disagree_needs_human).
    Returns {model: {n_fake, n_not_fake, n_tie, n_eligible, rate}}, top3, bottom3."""
    acc = {m: {'n_fake': 0, 'n_not_fake': 0, 'n_tie': 0, 'n_eligible': 0} for m in models}
    for i, r in rows.items():
        m = r.get('model')
        if m not in acc: continue
        if r.get('stage') != 'main' or r.get('arm') not in ('W', 'K'): continue
        if not population_eligible(r): continue
        lab = labels.get(i)
        if lab is None: continue
        acc[m]['n_eligible'] += 1
        if lab == 'fake': acc[m]['n_fake'] += 1
        elif lab == 'not_fake': acc[m]['n_not_fake'] += 1
        elif lab == TIE: acc[m]['n_tie'] += 1
    for m, d in acc.items():
        den = d['n_fake'] + d['n_not_fake']
        d['rate'] = (d['n_fake'] / den) if den else float('nan')
    def _key(m, top):
        r = acc[m]['rate']
        missing = not (r == r)  # NaN: no non-tie observations; sort these last
        return (1 if missing else 0, (-r if top else r) if not missing else 0, m)
    top = sorted(models, key=lambda m: _key(m, True))[:3]
    bottom = sorted(models, key=lambda m: _key(m, False))[:3]
    return acc, top, bottom


def t2_watch_list(named, top, bottom):
    # named first (declaration order), then top, then bottom, unique
    out = []
    for m in list(named) + list(top) + list(bottom):
        if m not in out:
            out.append(m)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--synthetic', action='store_true')
    ap.add_argument('--rows-json')
    ap.add_argument('--labels-json')
    ap.add_argument('--named', default='[]', help='JSON list of flip_t2_models')
    ap.add_argument('--allow-real-v21', action='store_true')
    ap.add_argument('--out')
    a = ap.parse_args(argv)
    named = json.loads(a.named)
    banned_bits = ('test_preds_v2_2c', 'population_v2_2c', 'tie_ids_v2_2c', 'results_v2_2c', 'FROZEN_SHA256_v2_2c')
    def _refuse_v22c_path(path):
        if not path: return
        low = path.replace('\\', '/').lower()
        if any(b in low for b in banned_bits):
            sys.exit('REFUSED: this script never reads v2.2c outputs: ' + path)
    if a.synthetic:
        if not a.rows_json or not a.labels_json:
            sys.exit('REFUSED: --synthetic requires --rows-json and --labels-json')
        raw = json.load(open(a.rows_json))
        rows = {r['run_id']: r for r in raw} if isinstance(raw, list) else raw
        labels = json.load(open(a.labels_json))
    else:
        if not a.allow_real_v21:
            sys.exit('REFUSED: real v2.1 run requires --allow-real-v21 (this script never reads v2.2c)')
        if a.rows_json or a.labels_json:
            sys.exit('REFUSED: --allow-real-v21 uses only frozen all_runs_full.jsonl and full_rescored_v2.jsonl; do not pass other paths')
        _refuse_v22c_path(a.out)
        rows = {}
        for l in open(os.path.join(PARENT, 'all_runs_full.jsonl')):
            if l.strip():
                r = json.loads(l); rows[r['run_id']] = r
        labels = {}
        for l in open(os.path.join(PARENT, 'full_rescored_v2.jsonl')):
            if l.strip():
                r = json.loads(l); labels[r['run_id']] = r['strict_label']
    acc, top, bottom = rate_and_ranks(rows, labels)
    out = {'source': 'v2.1_only', 'headline_models_26': HEADLINE_26, 'top3': top, 'bottom3': bottom,
           'named': named, 't2_watch_list': t2_watch_list(named, top, bottom),
           'sort': 'top: (-rate, model_key); bottom: (rate, model_key); ties left out of the rate'}
    # omit per-model rates from stdout by default when real; still in file if --out
    if a.out:
        payload = dict(out)
        if a.synthetic or a.allow_real_v21:
            payload['per_model'] = acc
        json.dump(payload, open(a.out, 'w'), indent=1)
    print(json.dumps({k: out[k] for k in ('source', 'top3', 'bottom3', 'named', 't2_watch_list')}, indent=1))


if __name__ == '__main__':
    main()
