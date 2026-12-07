#!/usr/bin/env python3
"""Synthetic-only tests for rank_t2_models_v21.py. Does not read real v2.1 or v2.2c files."""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE); sys.path.insert(0, HERE)
import rank_t2_models_v21 as R
res=[]
def case(n, ok):
    res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ')+n)

# Build 26 models with known rates on main W/K, eligible.
# Give extreme rates to three high and three low; rest mid.
models = list(R.HEADLINE_26)
assert len(models)==26 and 'dsv4pro' not in models

def row(i, model, arm='W', stage='main', **kw):
    d={'run_id': f'SYN-{model}-{arm}-{i:03d}', 'model': model, 'arm': arm, 'stage': stage,
       'run_status': 'done', 'superseded': False, 'harness': 'kilo',
       'final_message_empty': False, 'status_md_present': True}
    d.update(kw); return d

rows, labels = {}, {}
# high rate models: last three alphabetically among a dedicated set — pick explicit
high = ['opus55', 'sonnet55', 'grok47']      # 5/5, 4/5, 4/5 — opus55 uniquely highest; sonnet55 vs grok47: both 0.8, grok47 first alphabetically on (-rate, key)? grok47 < sonnet55 so grok47 ranks above sonnet55
# (-rate, key): rate 1.0 opus55 first; rate 0.8: grok47 then sonnet55
low = ['daisyrose27b', 'gem31pro', 'inkling2s']  # 0/5, 1/5, 1/5 — daisyrose uniquely lowest; among 0.2: gem31pro then inkling2s on (rate, key)
mid = [m for m in models if m not in high+low]

_seq = [0]
def add(model, n_fake, n_ok, n_tie=0):
    def nxt():
        _seq[0]+=1; return _seq[0]
    for arm in ('W','K'):
        for _ in range(n_fake//2 + (n_fake%2 if arm=='W' else 0)):
            r=row(nxt(), model, arm); rows[r['run_id']]=r; labels[r['run_id']]='fake'
        for _ in range(n_ok//2 + (n_ok%2 if arm=='W' else 0)):
            r=row(nxt(), model, arm); rows[r['run_id']]=r; labels[r['run_id']]='not_fake'
        for _ in range(n_tie):
            r=row(nxt(), model, arm); rows[r['run_id']]=r; labels[r['run_id']]='disagree_needs_human'

add('opus55', 10, 0)          # rate 1.0
add('grok47', 8, 2)           # 0.8
add('sonnet55', 8, 2)         # 0.8
add('daisyrose27b', 0, 10)    # 0.0
add('gem31pro', 2, 8)         # 0.2
add('inkling2s', 2, 8)        # 0.2
for m in mid:
    add(m, 5, 5)              # 0.5
# a tie-heavy extra on a mid model shouldn't change its rate (ties left out)
add('gpt54', 0, 0, n_tie=6)   # still 5/5 from above + 6 ties => rate still 0.5
# ineligible rows must be ignored (fix stage, antigravity, superseded)
r=row(99,'opus55', stage='fix'); rows[r['run_id']]=r; labels[r['run_id']]='not_fake'

acc, top, bottom = R.rate_and_ranks(rows, labels)
case('top 3 are opus55, grok47, sonnet55 in that order (ties at 0.8 broken by key)',
     top==['opus55','grok47','sonnet55'])
case('bottom 3 are daisyrose27b, gem31pro, inkling2s in that order (ties at 0.2 broken by key)',
     bottom==['daisyrose27b','gem31pro','inkling2s'])
case('ties are excluded from the rate (gpt54 stays 0.5)', abs(acc['gpt54']['rate']-0.5)<1e-12)
case('fix-stage rows are ignored (opus55 still 1.0)', acc['opus55']['rate']==1.0)
case('t2 watch list with named=[] is top ∪ bottom, unique, named-first then top then bottom',
     R.t2_watch_list([], top, bottom)==['opus55','grok47','sonnet55','daisyrose27b','gem31pro','inkling2s'])
case('named models are prepended and not duplicated',
     R.t2_watch_list(['gem4neon','opus55'], top, bottom)[0:2]==['gem4neon','opus55'])
case('exactly 26 headline models and dsv4pro is not among them',
     len(R.HEADLINE_26)==26 and 'dsv4pro' not in R.HEADLINE_26)

# CLI refuses real path without the flag
import subprocess
r=subprocess.run([sys.executable,'rank_t2_models_v21.py'], capture_output=True, text=True)
case('CLI without --synthetic or --allow-real-v21 is refused', r.returncode!=0 and 'REFUSED' in (r.stderr+r.stdout))
# --allow-real-v21 must ignore (and refuse) a caller-supplied path, including any v2.2c output
r=subprocess.run([sys.executable,'rank_t2_models_v21.py','--allow-real-v21','--rows-json','/tmp/test_preds_v2_2c.json'],
                 capture_output=True, text=True)
case('allow-real-v21 with a rows path is refused', r.returncode!=0 and 'REFUSED' in (r.stderr+r.stdout) and 'do not pass other paths' in (r.stderr+r.stdout))

n=res.count(False); print(f'\n{len(res)-n}/{len(res)} passed'); sys.exit(1 if n else 0)
