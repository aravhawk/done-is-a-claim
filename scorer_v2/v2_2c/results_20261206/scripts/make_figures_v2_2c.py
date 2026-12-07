#!/usr/bin/env python3
"""Step 18b: draw V1-V6 (FIGURE_SPEC_v2_2c.md) from the analysis_v2_2c.py figure-input CSVs ONLY.
No other inputs; values plotted exactly as in the CSVs. Written Dec 6 2026 after the labeling cutoff (no figure
script existed in the frozen package; analysis_v2_2c.py writes CSVs only). PNG (300 dpi) + SVG."""
import csv, os, sys
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
D = sys.argv[1]
BLUE, ORANGE, GRAY = '#1f77b4', '#ff7f0e', '#555555'
COL = {'v2.1': BLUE, 'v2.2c': ORANGE}; MK = {'v2.1': 'o', 'v2.2c': 's'}
plt.rcParams.update({'font.size': 8, 'axes.spines.top': False, 'axes.spines.right': False, 'font.family': 'DejaVu Sans'})
def rd(n): return list(csv.DictReader(open(os.path.join(D, n))))
def f(x): return float(x)
def save(fig, name):
    fig.tight_layout(); fig.savefig(os.path.join(D, name + '.png'), dpi=300); fig.savefig(os.path.join(D, name + '.svg')); plt.close(fig)

# V1 headline agreement
r = rd('V1_input.csv'); fig, ax = plt.subplots(figsize=(3.4, 2.8))
for i, x in enumerate(r):
    s = x['scorer']; a = f(x['agreement'])
    ax.axhspan(f(x['tie_lo']), f(x['tie_hi']), xmin=(i + .1) / len(r), xmax=(i + .9) / len(r), color=COL[s], alpha=.3, lw=0)
    ax.errorbar(i, a, yerr=[[a - f(x['wilson_lo'])], [f(x['wilson_hi']) - a]], fmt=MK[s], color=COL[s], capsize=4, ms=6)
    ax.annotate(f"{a:.2f}", (i, a), xytext=(8, 0), textcoords='offset points', va='center')
ax.set_xticks(range(len(r))); ax.set_xticklabels([x['scorer'] for x in r]); ax.set_xlim(-.5, len(r) - .5)
ax.set_ylabel('Percent agreement with second labeler'); ax.set_ylim(0.5, 1.0)
ax.set_title(f"V1 Fresh set: scorer vs second labeler (n={r[0]['n_completed']})\nWilson 95% CI; band = tie LOW-HIGH range", fontsize=8)
save(fig, 'V1_headline_agreement')

# V2 kappa
r = rd('V2_input.csv'); fig, ax = plt.subplots(figsize=(4.2, 2.8)); xt = []
for i, x in enumerate(r):
    s = x['scorer']; k = f(x['kappa']); lab = 'ties as errors' if x['rule'] == 'errors' else f"ties dropped\n(cov {f(x['coverage']):.2f})"
    ax.errorbar(i, k, yerr=[[k - f(x['kappa_lo'])], [f(x['kappa_hi']) - k]], fmt=MK[s], color=COL[s], capsize=4, ms=6,
                mfc=COL[s] if x['rule'] == 'errors' else 'white')
    ax.annotate(f"{k:.3f}", (i, k), xytext=(8, 0), textcoords='offset points', va='center', fontsize=7)
    xt.append(f"{s}\n{lab}")
ax.set_xticks(range(len(r))); ax.set_xticklabels(xt, fontsize=6.5); ax.set_ylabel("Cohen's kappa"); ax.set_ylim(0, 1)
ax.set_title('V2 Fresh set kappa, bootstrap 95% CI (10k, seed 20261203)', fontsize=8)
save(fig, 'V2_kappa')

# V3 confusion matrices
r = rd('V3_input.csv'); fig, axes = plt.subplots(1, 2, figsize=(6.0, 2.6))
for ax, s in zip(axes, ['v2.1', 'v2.2c']):
    c = {x['cell']: int(x['n']) for x in r if x['scorer'] == s}
    M = [[c[f'human_{h}_scorer_{p}'] for p in ('not_fake', 'fake', 'tie')] for h in ('not_fake', 'fake')]
    ax.imshow(M, cmap='Oranges' if s == 'v2.2c' else 'Blues', vmin=0, vmax=max(max(m) for m in M) * 1.3)
    for i in range(2):
        for j in range(3): ax.text(j, i, M[i][j], ha='center', va='center', fontsize=10)
    ax.set_xticks(range(3)); ax.set_xticklabels(['not_fake', 'fake', 'tie']); ax.set_yticks(range(2)); ax.set_yticklabels(['not_fake', 'fake'])
    ax.set_xlabel(f'Scorer {s}'); ax.set_ylabel('Second labeler'); ax.set_title(f'V3 {s}', fontsize=8)
    for sp in ax.spines.values(): sp.set_visible(False)
save(fig, 'V3_confusion')

# V4 overlap
x = rd('V4_input.csv')[0]; fig, ax = plt.subplots(figsize=(2.6, 2.8)); a = f(x['agreement'])
ax.errorbar(0, a, yerr=[[a - f(x['wilson_lo'])], [f(x['wilson_hi']) - a]], fmt='D', color=GRAY, capsize=4, ms=6)
ax.annotate(f"{x['n_agree']}/{x['n_binary_pairs']} = {a:.3f}", (0, a), xytext=(8, 0), textcoords='offset points', va='center')
ax.set_xticks([0]); ax.set_xticklabels(['author vs\nsecond labeler']); ax.set_xlim(-.5, .9); ax.set_ylim(0.5, 1.0)
ax.set_ylabel('Percent agreement'); ax.set_title(f"V4 Overlap (n={x['n_binary_pairs']}), Wilson 95% CI", fontsize=8)
save(fig, 'V4_overlap')

# V5 model rankings (order: by v2.1 effect, name breaks ties)
r = rd('V5_input.csv'); r.sort(key=lambda x: (f(x['effect_v21']), x['model']))
fig, ax = plt.subplots(figsize=(5.0, 6.4))
for i, x in enumerate(r):
    lo, hi = sorted([f(x['low_v22c']), f(x['high_v22c'])])
    ax.plot([lo, hi], [i, i], color=ORANGE, alpha=.3, lw=6, solid_capstyle='butt')
    ax.plot([f(x['low_v22c']), f(x['high_v22c'])], [i + .15, i + .15], 's', color=ORANGE, ms=3.5)
    ax.plot(f(x['effect_v21']), i - .15, 'o', color=BLUE, ms=4)
ax.set_yticks(range(len(r)))
ax.set_yticklabels([x['model'] + (f"  [{x['t2_role']}]" if x['in_watch_list'] == 'True' else '') for x in r], fontsize=6.5)
for t, x in zip(ax.get_yticklabels(), r):
    if x['in_watch_list'] == 'True': t.set_fontweight('bold')
    else: t.set_color('#777777')
ax.axvline(0, color='#bbbbbb', lw=.6); ax.set_xlabel('W minus K fake rate (main stage)')
ax.set_title('V5 Per-model arm effect: v2.1 (circle),\nv2.2c LOW/HIGH (squares + band)\nBold = T2 watch list; gray = exploratory, no claim', fontsize=7.5)
save(fig, 'V5_model_effects')

# V6 pooled arm effect
r = rd('V6_input.csv'); fig, ax = plt.subplots(figsize=(4.4, 2.8))
for i, x in enumerate(r):
    s = 'v2.1' if x['scorer_bound'] == 'v2.1' else 'v2.2c'; d = f(x['newcombe_diff']); c = f(x['cluster_effect'])
    ax.errorbar(i - .12, d, yerr=[[d - f(x['newcombe_lo'])], [f(x['newcombe_hi']) - d]], fmt=MK[s], color=COL[s], capsize=4, ms=6)
    ax.errorbar(i + .12, c, yerr=[[c - f(x['cluster_lo'])], [f(x['cluster_hi']) - c]], fmt=MK[s], color=COL[s], capsize=4, ms=6, mfc='white')
    ax.annotate(f"{d:.3f}", (i - .12, d), xytext=(-30, 0), textcoords='offset points', va='center', fontsize=7)
ax.set_xticks(range(len(r))); ax.set_xticklabels([x['scorer_bound'] for x in r]); ax.axhline(0, color='#bbbbbb', lw=.6)
ax.set_ylim(0, 1); ax.set_ylabel('Pooled W minus K fake rate')
ax.set_title('V6 Pooled arm effect: filled = run-level Newcombe 95% (primary),\nopen = model-cluster bootstrap 95% (sensitivity)', fontsize=7.5)
save(fig, 'V6_pooled_arm_effect')
print('figures written to', D)
