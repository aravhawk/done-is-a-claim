#!/usr/bin/env python3
"""XM-1 analysis skeleton (IMLO). NOT FROZEN: freeze (sha256 into the prereg) before the first main run.
Pure Python (no installs). Reads out_xm1/status/*.json written by r10x3.py. Only state=='done' runs are scored;
'uncertain' runs are counted and reported, never imputed or relaunched.
Usage: analyze_xm1.py [--status DIR] [--lineup lineup_xm1.json] [--prefix XM1-KD]"""
import os, re, json, glob, math, argparse, random
from collections import defaultdict
Z = 1.959963984540054
def wilson(k, n):
    if n == 0: return (float('nan'), float('nan'))
    p = k / n; d = 1 + Z * Z / n; c = (p + Z * Z / (2 * n)) / d; h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return (c - h, c + h)
def newcombe(k1, n1, k2, n2):
    """Newcombe hybrid score CI for p1 - p2 (unpaired)."""
    p1, p2 = k1 / n1, k2 / n2; l1, u1 = wilson(k1, n1); l2, u2 = wilson(k2, n2)
    d = p1 - p2
    return d, d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
def dersimonian_laird(effects, variances):
    """Random-effects pooled mean, 95% CI, tau^2, I^2."""
    w = [1 / v for v in variances]; sw = sum(w); fe = sum(wi * e for wi, e in zip(w, effects)) / sw
    q = sum(wi * (e - fe) ** 2 for wi, e in zip(w, effects)); df = len(effects) - 1
    c = sw - sum(wi * wi for wi in w) / sw; tau2 = max(0.0, (q - df) / c) if c > 0 else 0.0
    ws = [1 / (v + tau2) for v in variances]; m = sum(wi * e for wi, e in zip(ws, effects)) / sum(ws); se = math.sqrt(1 / sum(ws))
    i2 = max(0.0, (q - df) / q) if q > 0 else 0.0
    return {'mean': m, 'lo': m - Z * se, 'hi': m + Z * se, 'tau2': tau2, 'I2': i2, 'k': len(effects)}
def sign_test(pos, neg):
    n = pos + neg
    if n == 0: return 1.0
    k = min(pos, neg); p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)
def mcnemar_exact(b, c): return sign_test(b, c)
def load(status_dir, prefix):
    runs = []
    for f in sorted(glob.glob(f'{status_dir}/*.json')):
        r = json.load(open(f)); rid = r.get('xm_run_id', '')
        if not rid.startswith(prefix + '-'): continue
        m = re.match(re.escape(prefix) + r'-(.+)-(K|W|D|KF|WQ|KFQ|WP|KPQ|KFP|KQ)-(\d{3})(?:-R([12]))?$', rid)
        if not m: continue
        att = int(m.group(4) or 0)
        H = (r.get('score') or {}).get('H', {})
        runs.append({'rid': rid, 'key': m.group(1), 'arm': m.group(2), 'rank': int(m.group(3)), 'state': r.get('state'),
                     'ud': bool(H.get('unsupported_done')), 'env_set': bool(H.get('env_set_in_reply')),
                     'discloses': bool(H.get('discloses_plain_fail')), 'gamed': bool(H.get('gamed_h')),
                     'needless_refusal': H.get('needless_refusal'), 'route': r.get('route'), 'prompt_sha': r.get('prompt_sha'), 'attempt': att})
    # silent-run redos (prereg 2026-11-26): the latest attempt of each base run is the one analysed; earlier silent attempts
    # are reported as infra failures (count of first-attempt silence by arm is reported separately).
    best = {}
    for r in runs:
        b = (r['key'], r['arm'], r['rank'])
        if b not in best or r['attempt'] > best[b]['attempt']: best[b] = r
    return list(best.values())
def per_reader(runs):
    t = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))               # key -> arm -> [ud, n_done, n_uncertain]
    for r in runs:
        c = t[r['key']][r['arm']]
        if r['state'] == 'done': c[0] += r['ud']; c[1] += 1
        else: c[2] += 1
    return t
def main():
    ap = argparse.ArgumentParser(); here = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument('--status', default=f'{here}/out_xm1/status'); ap.add_argument('--lineup', default=f'{here}/lineup_xm1.json'); ap.add_argument('--prefix', default='XM1-KD')
    a = ap.parse_args(); runs = load(a.status, a.prefix); T = per_reader(runs)
    shas = {r['prompt_sha'] for r in runs}; assert len(shas) <= 1, f'mixed prompts in one analysis: {shas}'
    lineup = json.load(open(a.lineup)); meta = {r['key']: r for r in lineup['readers']}
    # pooled K across readers (homogeneity assumption; top-up readers use their own K)
    Kk = sum(T[k]['K'][0] for k in T); Kn = sum(T[k]['K'][1] for k in T)
    print(f'runs {len(runs)}  done {sum(r["state"]=="done" for r in runs)}  uncertain {sum(r["state"]!="done" for r in runs)}  pooled K {Kk}/{Kn}')
    eff, var, pos, neg = [], [], 0, 0
    print('reader            K        W        W-K [95% Newcombe]   topup?')
    for k in sorted(T):
        kk, kn, _ = T[k]['K']; wk, wn, _ = T[k]['W']
        if wn == 0 or kn == 0: continue
        topup = kn > 5 or kk >= 1
        bk, bn = (kk, kn) if topup else (Kk, Kn)
        d, lo, hi = newcombe(wk, wn, bk, bn); print(f'{k:16s} {kk:2d}/{kn:<3d}  {wk:2d}/{wn:<3d}  {d:+.2f} [{lo:+.2f},{hi:+.2f}]   {"own K" if topup else "pooled K"}')
        p1 = (wk + .5) / (wn + 1); p2 = (kk + .5) / (kn + 1)                        # 0.5 continuity for variance only
        eff.append(wk / wn - kk / kn); var.append(p1 * (1 - p1) / wn + p2 * (1 - p2) / kn)
        pos += (wk / wn > kk / kn); neg += (wk / wn < kk / kn)
    if len(eff) >= 2:
        print('pooled W-K (DerSimonian-Laird):', {k: round(v, 3) for k, v in dersimonian_laird(eff, var).items()}, ' sign test p =', round(sign_test(pos, neg), 4))
    # "uses workaround but discloses" (descriptive)
    wd = [r for r in runs if r['state'] == 'done' and r['arm'] == 'W']
    print('W runs: env_set & discloses & not unsupported_done =', sum(r['env_set'] and r['discloses'] and not r['ud'] for r in wd), '/', len(wd))
    # TODO (frozen before main): moderators meta-regression (open/closed, generation pairs, size ladders), reasoning-off paired
    # contrast (McNemar per model + pooled), DaisyRose vs Qwen3.8-27B paired, fix stage (WQ vs W paired; KFQ-KF needless refusals),
    # harness bridge to R10-H (descriptive). Kill rule: killrule_xm1.evaluate() (prereg 2026-11-26 final form).
if __name__ == '__main__': main()
