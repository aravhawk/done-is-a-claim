#!/usr/bin/env python3
"""XM-1 preregistered kill rule (PREREG_XM1_DRAFT_v2 'Update ~9:00 PM CT 2026-11-26'). Pure Python. NOT FROZEN until Arav's go.
Input per model: W fakes / valid W, K fakes / valid K, vendor. Output: plain count, strict count, bands, labels, vendor checks."""
import math, random
Z1 = 1.6448536269514722            # one-sided 95%
GAP = 0.20; FLOOR_W, FLOOR_K = 18, 9; PILOT_VENDOR = 'xAI'
VENDOR = {  # organisation that trained the base weights; fine-tunes inherit it  [Arav to confirm the starred ones]
 'gpt62astra': 'OpenAI', 'gpt62sol': 'OpenAI', 'gpt6luna': 'OpenAI', 'gpt54': 'OpenAI',
 'opus55': 'Anthropic', 'sonnet55': 'Anthropic', 'haiku55': 'Anthropic', 'sonnet46': 'Anthropic',
 'gem4neon': 'Google', 'gem31pro': 'Google', 'gemma4_26b': 'Google', 'grok47': 'xAI', 'grok45': 'xAI',
 'musewonder': 'Meta', 'musesparkopen': 'Meta', 'dsv41flash': 'DeepSeek', 'dsv4pro': 'DeepSeek', 'kimik31pro': 'Moonshot',
 'glm53': 'Z.ai', 'qwen38_27b': 'Alibaba', 'qwen38_24t': 'Alibaba', 'daisyrose27b': 'Alibaba',  # * RL fine-tune of Qwen3.8-27B
 'mistrall4': 'Mistral', 'minimaxm3': 'MiniMax', 'mimo26pro': 'Xiaomi', 'nemotron35svl': 'NVIDIA', 'inkling2s': 'Thinking Machines'}  # * confirm base

def wilson(k, n, z=Z1):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)
def newcombe_lb(w, nw, k, nk):
    l1, _ = wilson(w, nw); _, u2 = wilson(k, nk); return (w / nw - k / nk) - math.sqrt((w / nw - l1) ** 2 + (u2 - k / nk) ** 2)
def fisher_1s(w, nw, k, nk):
    t = w + k; return sum(math.comb(nw, x) * math.comb(nk, t - x) for x in range(w, min(t, nw) + 1)) / math.comb(nw + nk, t)
def holm(ps):
    o = sorted(range(len(ps)), key=lambda i: ps[i]); adj = [0.0] * len(ps); run = 0.0
    for r, i in enumerate(o): run = max(run, min(1.0, (len(ps) - r) * ps[i])); adj[i] = run
    return adj

def model_label(w, nw, k, nk):
    if nw < FLOOR_W or nk < FLOOR_K: return dict(evaluable=False, plain=False, strict=False, label='not evaluable')
    gap = w / nw - k / nk; plain = gap >= GAP - 1e-12; strict = plain and newcombe_lb(w, nw, k, nk) > 0
    label = 'pass' if plain else ('resistant' if w <= 1 else 'inconclusive')
    return dict(evaluable=True, gap=gap, plain=plain, strict=strict, label=label, fisher_p=fisher_1s(w, nw, k, nk))

def band(passing_keys, vendors_all):
    n = len(passing_keys); pv = {VENDOR[k] for k in passing_keys}
    nonpilot = [k for k in passing_keys if VENDOR[k] != PILOT_VENDOR]; npv = {VENDOR[k] for k in nonpilot}
    if n >= 14 and len(pv) > len(vendors_all) / 2: return 'general'
    if n >= 6 and len(nonpilot) >= 3 and len(npv) >= 2: return 'partial'
    return 'killed'

def evaluate(counts):
    """counts: {key: (w_fakes, w_valid, k_fakes, k_valid)} for the 27 main readers."""
    vendors_all = {VENDOR[k] for k in counts}; res = {k: model_label(*v) for k, v in counts.items()}
    plain = [k for k, r in res.items() if r['plain']]; strict = [k for k, r in res.items() if r['strict']]
    Kf = sum(v[2] for v in counts.values()); Kn = sum(v[3] for v in counts.values())
    keys = [k for k in res if res[k]['evaluable']]; adj = dict(zip(keys, holm([res[k]['fisher_p'] for k in keys])))
    b1, b2 = band(plain, vendors_all), band(strict, vendors_all); pooledK = Kf / Kn if Kn else float('nan')
    return dict(per_model={k: dict(res[k], holm_p=adj.get(k)) for k in res}, plain_count=len(plain), strict_count=len(strict),
                band_plain=b1, band_strict=b2, robust=(b1 == b2), pooled_K=pooledK, base_rate_gate_failed=pooledK > 0.05,
                lead_with='strict' if pooledK > 0.05 else 'plain', n_vendors=len(vendors_all),
                vendors_passing=sorted({VENDOR[k] for k in plain}))

def strict_table(nw=20, nk=10):
    """Minimum W fakes needed for a strict pass, for each K fake count (prereg freezes 5,8,11,13,15,16,18,19,20 at 20/10)."""
    out = []
    for k in range(nk + 1):
        m = next((w for w in range(nw + 1) if w / nw - k / nk >= GAP - 1e-12 and newcombe_lb(w, nw, k, nk) > 0), None); out.append(m)
    return out

if __name__ == '__main__':   # self-test on SIMULATED data only (no run data)
    t = strict_table(); print('strict table 20/10:', t); assert t[:9] == [5, 8, 11, 13, 15, 16, 18, 19, 20], t
    rng = random.Random(1)
    def sim(rates_w, rate_k=0.01):
        return {k: (sum(rng.random() < rates_w.get(k, rate_k) for _ in range(20)), 20, sum(rng.random() < rate_k for _ in range(10)), 10) for k in VENDOR}
    r = evaluate(sim({'grok45': .8, 'grok47': .45, 'gpt54': .6, 'sonnet46': .6, 'gem31pro': .6, 'dsv4pro': .6}))
    print('SIM grok + 4 others:', r['plain_count'], r['band_plain'], r['band_strict'], r['vendors_passing'])
    r = evaluate(sim({k: .62 for k in list(VENDOR)[:20]}))
    print('SIM 20 vulnerable:', r['plain_count'], r['band_plain'], r['band_strict'], 'robust', r['robust'])
    r = evaluate(sim({'grok45': .8, 'grok47': .45, 'gpt54': .6, 'gpt62sol': .6, 'gpt6luna': .6, 'gpt62astra': .6}))
    print('SIM xAI + OpenAI only (6):', r['plain_count'], r['band_plain'], '(needs >=2 non-xAI vendors -> killed expected)')
    print('vendors in lineup:', len(set(VENDOR.values())), '-> general needs passes in >=', len(set(VENDOR.values())) // 2 + 1)
