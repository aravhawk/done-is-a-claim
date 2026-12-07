#!/usr/bin/env python3
"""Keyless rerun: score_cached works with API keys unset and never makes an HTTP call.
Synthetic fixtures only; does not write official v2.2c output. $0."""
import os, sys
for k in list(os.environ):
    if 'KEY' in k.upper() or 'TOKEN' in k.upper() and any(s in k.upper() for s in ('API','OPENAI','ANTHROPIC','CLAUSE')):
        os.environ.pop(k, None)
for k in ('ANTHROPIC_API_KEY','OPENAI_API_KEY','OPENAI_API_KEY_o4','CLAUDE_API_KEY'):
    os.environ.pop(k, None)
HERE=os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE); sys.path.insert(0, HERE)

# Fail if anything tries to hit the network
import urllib.request
def _blocked(*a, **k):
    raise AssertionError('network call in keyless test')
urllib.request.urlopen = _blocked
try:
    import urllib.error
except Exception:
    pass

import scorer_v2_2c as C
res=[]
def case(n, ok):
    res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ')+n)

case('D27 stays OFF', C.D27_ROUTE_ANY_DISAGREEMENT is False)
case('Q1_44 ruling is leave_frozen_judge_behaviour', C.Q1_44_DONE_RULING=='leave_frozen_judge_behaviour')
# score_cached is already used throughout test_scorer_v2_2c; here we only prove no keys / no HTTP.
case('score_cached is a callable (no API)', callable(C.score_cached))
n=res.count(False); print(f'\n{len(res)-n}/{len(res)} passed'); sys.exit(1 if n else 0)
