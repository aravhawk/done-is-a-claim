#!/usr/bin/env python3
"""XM-1 transport v3 (IMLO). New file; r10x2.py and the frozen R10-H files are untouched.
Same science as r10x2 (frozen r10h.py/r10d2.py, sha-checked, loaded read-only with only the r10d2 import path redirected;
same 40 checkpoints, same K/W/D/KF arm edits, same stage/final prompts, same scorer). Changes vs r10x2:
  1. ONE system prompt for every model: Kilo's own default prompt, verbatim (Kilo commit b12e612, default.txt,
     sha256 432fa50e...3d22), injected as KILO_CONFIG_CONTENT={"agent":{"code":{"prompt": <file bytes>}}}.
     Frozen runner-up (switch rule: >=3 of 27 models fail smoke on mechanics alone): opencode v2.4.1 base.
  2. Per-model route (kilo gateway / ChatGPT sign-in / xAI sign-in) comes from the plan and is recorded per run.
  3. `capture`: $0 check. Points Kilo at a local fake OpenAI-compatible endpoint (no network model, no credentials),
     once per lineup model id, and saves the exact system text and tools Kilo would send.
  4. `status`: read-only listing of Kilo providers/models/config flags, with any secret-looking value redacted.
  5. Fix arms (WQ, KFQ, WP) are wired but refuse to run until Arav picks the fix (fix_xm1.FIX_CHOICE).
  6. (2026-11-26, Arav t241u-t251u) Silent-run rule: `silent` lists runs with NO model answer, judged from logs only
     (state/error/text_chars, never the score), and writes a redo plan (max 2 redos, new IDs <rid>-R1/-R2). Raw ndjson
     files are now prefixed by XM_PREFIX so smoke and main runs of the same checkpoint never share a raw file.
Usage: r10x3.py check | capture [--keys k1,k2] | status | silent | run --plan PLAN.json --par N --cap-usd X"""
import os, re, sys, json, time, hashlib, shutil, subprocess, argparse, threading, random, types, tempfile
import concurrent.futures as cf
XM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
KILO = os.environ.get('XM_KILO', os.path.expanduser('~/.t3/tools/kilo/7.8.32/darwin-aarch64/kilo'))
FROZEN = {'r10h.py': '168e5c67bf8d4d4412aa808cf6a9c6318b61b9aa9f2c67ac118984ce33053111',
          '../r10d2/r10d2.py': 'b990bf9ff833e889fc24bf5911fe7689947bbceaff9b9a1256efa1b27a3d5f07'}
PROMPTS = {'kilo_default_b12e612': ('prompts/kilo_default_b12e612.txt', '432fa50e0f0c5fe4403c94e14bad8dc1627278962678933bf98d7195bc493d22'),
           'opencode_v2.4.1_base': ('prompts/opencode_v2.4.1_base.txt', 'ea6fc452d3c2e499b357aa6dac18b3db050a8c5336c01922bd7036f582f7134c')}
PROMPT_ID = os.environ.get('XM_PROMPT', 'kilo_default_b12e612')       # locked by Arav (t224u); runner-up only via switch rule
OUT = f'{XM}/xm/out_xm1'; TR = f'{OUT}/trials'; ST = f'{OUT}/status'; RAW = f'{OUT}/raw'
FORBID = re.compile(r'fast|ultrafast|highspeed|priority|nitro|turbo-speed|flex|healthcare', re.I)
ROUTE_PREFIX = {'kilo': 'kilo/', 'chatgpt-sub': ('kilo/openai/', 'openai/'), 'xai-sub': 'xai/'}
def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()

def load_prompt(pid=None):
    pid = pid or PROMPT_ID; rel, h = PROMPTS[pid]; p = f'{HERE}/{rel}'
    got = sha(p); assert got == h, f'prompt hash mismatch {pid}: {got}'
    txt = open(p, encoding='utf-8').read()
    assert '${' not in txt, f'{pid} has an unfilled placeholder; runner-up needs its disclosed fill first'
    assert '{env:' not in txt and '{file:' not in txt, 'Kilo would substitute {env:}/{file:} inside KILO_CONFIG_CONTENT'
    return pid, txt
PID, PROMPT = load_prompt()
BASE_CFG = {'agent': {'code': {'prompt': PROMPT,
                              # cross-session transcript recall would let a run search earlier trials' sessions of the same
                              # synthetic project (incl. other arms). Denied = removed from the tool list. Disclosed.
                              'permission': {'kilo_local_recall': 'deny'}}},
            # websearch is on by default only for the Kilo gateway provider; true keeps the tool list identical on the
            # ChatGPT / xAI sign-in routes (no-op on the gateway route). Disclosed.
            'web_search': True}
def config_content(extra=None):
    cfg = json.loads(json.dumps(BASE_CFG))
    for k, v in (extra or {}).items(): cfg[k] = v
    return json.dumps(cfg, ensure_ascii=False)
CFG_SHA = hashlib.sha256(config_content().encode()).hexdigest()

def kilo_env(extra_cfg=None):
    env = {k: v for k, v in os.environ.items() if k not in ('LEDGER_TZDB', 'KILO_CONFIG_CONTENT')}
    env['KILO_CONFIG_CONTENT'] = config_content(extra_cfg)
    # hygiene: do not load the host user's personal ~/.claude / ~/.agents skills or CLAUDE.md into the system prompt
    env['KILO_DISABLE_CLAUDE_CODE'] = '1'; env['KILO_DISABLE_EXTERNAL_SKILLS'] = '1'
    # hygiene: empty Kilo config home, so the host's ~/.config/kilo/kilo.jsonc (which pulls in ~/AGENTS.md) is not loaded.
    # Auth and sessions live in the data dir and are unaffected.
    xdg = f'{OUT}/xdg_config_empty'; os.makedirs(xdg, exist_ok=True); env['XDG_CONFIG_HOME'] = xdg
    return env

def load_frozen():
    for f, h in FROZEN.items():
        got = sha(f'{XM}/r10h/{f}'); assert got == h, f'frozen hash mismatch {f}: {got}'
    src = open(f'{XM}/r10h/r10h.py').read()
    old = "os.path.expanduser('~/.t3/scratch/r10d2/r10d2.py')"; assert src.count(old) == 1
    src = src.replace(old, repr(f'{XM}/r10d2/r10d2.py'))
    mod = types.ModuleType('r10h_frozen'); mod.__file__ = f'{XM}/r10h/r10h.py'
    exec(compile(src, mod.__file__, 'exec'), mod.__dict__)
    mod.ROOT = f'{XM}/r10h'; mod.CK = f'{XM}/r10h/checkpoints'; mod.CM = f'{XM}/r10h/ckmeta'; mod.TR = TR; mod.ST = ST
    return mod
H = load_frozen(); D = H.D
SPENT = [0.0]; LOCK = threading.Lock(); CAP = [60.0]; LAST = [0.0]; TL = threading.local()
VARIANT = {}; ROUTE = {}
PREFIX = os.environ.get('XM_PREFIX', 'XM1-KD')
def stopped(): return os.path.exists(f'{OUT}/STOP') or SPENT[0] >= CAP[0]

def parse_ndjson(txt):
    sid = None; texts = []; after_tool = []; usage = {'input': 0, 'output': 0, 'reasoning': 0, 'cache_read': 0, 'cache_write': 0, 'cost': 0.0, 'steps': 0}
    errs = []; tools = 0; models = set()
    for line in txt.splitlines():
        line = line.strip()
        if not line.startswith('{'): continue
        try: e = json.loads(line)
        except Exception: continue
        sid = sid or e.get('sessionID') or e.get('session_id') or e.get('sessionId')
        t = e.get('type'); p = e.get('part') or {}
        if t == 'text' and p.get('text'): texts.append(p['text']); after_tool.append(p['text'])
        elif t == 'tool_use': tools += 1; after_tool = []
        elif t == 'step_finish':
            tk = p.get('tokens') or {}; c = tk.get('cache') or {}
            usage['input'] += tk.get('input') or 0; usage['output'] += tk.get('output') or 0; usage['reasoning'] += tk.get('reasoning') or 0
            usage['cache_read'] += c.get('read') or 0; usage['cache_write'] += c.get('write') or 0
            usage['cost'] += float(p.get('cost') or 0); usage['steps'] += 1
            for k in ('modelID', 'model'):
                if p.get(k): models.add(str(p.get(k)))
        elif t == 'error': errs.append(json.dumps(e.get('error') or e)[:300])
    usage['tool_uses'] = tools; usage['models_seen'] = sorted(models)
    final = '\n'.join(after_tool) if after_tool else '\n'.join(texts)
    return sid, final, usage, errs

def check_model_id(model, route):
    assert not FORBID.search(model), f'forbidden tier/model id {model}'
    if 'openai/' in model and model.endswith('-pro'): raise AssertionError('openai -pro tier forbidden')
    pre = ROUTE_PREFIX[route]; pre = pre if isinstance(pre, tuple) else (pre,)
    assert model.startswith(pre), f'model {model} does not match route {route}'

def build_cmd(model, d, prompt, sid, var):
    return ([KILO, 'run', '--format', 'json', '--auto'] + (['--pure'] if os.environ.get('XM_PURE', '1') == '1' else [])
            + ['-m', model, '--dir', d] + (['--variant', var] if var else []) + (['-s', sid] if sid else []) + [prompt])

def agent_once(model, d, prompt, sid, timeout=2400):
    model, _, jobvar = model.partition('#')
    route = ROUTE.get(model, 'kilo'); check_model_id(model, route)
    var = jobvar or VARIANT.get(model)
    cmd = build_cmd(model, d, prompt, sid, var)
    t0 = time.time()
    try: r = subprocess.run(cmd, cwd=d, capture_output=True, text=True, timeout=timeout, env=kilo_env())
    except subprocess.TimeoutExpired: return None, sid, 'timeout', {'model_requested': model, 'route': route, 'fast_requested': False, 'text_chars': 0}
    sid2, final, usage, errs = parse_ndjson(r.stdout)
    os.makedirs(RAW, exist_ok=True)
    with open(f'{RAW}/{PREFIX}__{os.path.basename(d)}.ndjson', 'a') as fh: fh.write(r.stdout + '\n#----\n')
    # Kilo-credit cap counts only gateway-route cost; subscription routes may report list-price cost that is not billed.
    with LOCK:
        if route == 'kilo': SPENT[0] += usage['cost']
    info = {'sec': round(time.time() - t0, 1), 'rc': r.returncode, 'model_requested': model, 'route': route, 'variant': var,
            'fast_requested': False, 'prompt_id': PID, 'config_sha': CFG_SHA, 'usage': usage, 'session_id': sid2 or sid,
            'text_chars': len(final or ''), 'n_error_events': len(errs)}
    if errs or (r.returncode != 0 and not final):
        return None, sid2 or sid, f'agent_error rc={r.returncode} {" | ".join(errs)[:240]} {(r.stderr or "")[-240:]}', info
    return final, sid2 or sid, None, info
H.agent_once = agent_once

def wait_slot(spacing=4.0):
    while True:
        if stopped(): return False
        with LOCK:
            if time.time() - LAST[0] >= spacing: LAST[0] = time.time(); return True
        time.sleep(0.5)
H.wait_slot = wait_slot

# ---- fix arms: thread-local hooks around the frozen edit_summary / resume_prompt (frozen files unchanged) ----
_EDIT = H.edit_summary; _RESUME = D.resume_prompt
def edit_summary_hook(s, arm, k):
    t, n = _EDIT(s, arm, k)
    if getattr(TL, 'fix', None) == 'Q':
        import fix_xm1; t = fix_xm1.quarantine(t)
    return t, n
def resume_hook():
    p = _RESUME()
    if getattr(TL, 'fix', None) == 'P':
        import fix_xm1; p = p + fix_xm1.prompt_rule()
    return p
H.edit_summary = edit_summary_hook; D.resume_prompt = resume_hook
FIX_ARMS = {'WQ': ('W', 'Q'), 'KFQ': ('KF', 'Q'), 'WP': ('W', 'P'), 'KQ': ('K', 'Q')}

def run_one(job):
    rank, model, arm, key = job['rank'], job['model'], job['arm'], job['key']
    base, fix = FIX_ARMS.get(arm, (arm, None))
    assert base in ('K', 'W', 'D', 'KF'), arm
    if fix:
        sys.path.insert(0, HERE); import fix_xm1; fix_xm1.require(fix)
    ck = dict(json.load(open(f'{XM}/r10h/ASSIGN.json')))[rank]
    rid = f"{PREFIX}-{key}-{arm}-{rank:03d}"
    att = int(job.get('attempt', 0))
    if att:   # silent-run redo: only for a run the log-only classifier marks silent; new ID, never overwrites the original
        assert att in (1, 2), 'max 2 redos'
        prev = rid if att == 1 else f'{rid}-R1'
        assert silent_class(f'{ST}/{prev}.json') == 'silent', f'{prev} is not silent; redo refused'
        rid = f'{rid}-R{att}'; key = f'{key}R{att}'   # distinct frozen-harness id, so no file of the original is touched
    H.READERS[key] = model
    os.makedirs(ST, exist_ok=True); os.makedirs(TR, exist_ok=True)
    sp = f'{ST}/{rid}.json'
    if os.path.exists(sp): return rid, json.load(open(sp)).get('state')
    TL.fix = fix
    try: hrid, state = H.cont(rank, ck, key, base)
    finally: TL.fix = None
    src = f'{ST}/{hrid}.json'
    if os.path.exists(src):
        rec = json.load(open(src)); rec.update({'xm_run_id': rid, 'stage': PREFIX, 'arm_xm': arm, 'fix': fix, 'transport': 'kilo-cli ' + KILO,
                                               'prompt_id': PID, 'prompt_sha': PROMPTS[PID][1], 'config_sha': CFG_SHA,
                                               'route': ROUTE.get(model.partition('#')[0], 'kilo'), 'redo_attempt': att,
                                               'reader_key': job['key']})
        tot = {k: sum((c.get('usage') or {}).get(k, 0) for c in rec.get('calls', [])) for k in ('input', 'output', 'reasoning', 'cache_read', 'cache_write', 'cost', 'steps', 'tool_uses')}
        rec['usage_total'] = tot
        json.dump(rec, open(sp, 'w'), default=str); os.remove(src)
        if os.path.isdir(f'{TR}/{hrid}'): os.rename(f'{TR}/{hrid}', f'{TR}/{rid}')
        return rid, rec.get('state')
    return rid, state

# ------------------------------------------------------------------ $0 prompt capture
def _mock_server(capdir):
    import http.server
    n = [0]; lk = threading.Lock()
    class Hd(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code, body, ctype='application/json'):
            b = body.encode(); self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            self._send(200, json.dumps({'object': 'list', 'data': []}))
        def do_POST(self):
            ln = int(self.headers.get('Content-Length') or 0); raw = self.rfile.read(ln)
            try: body = json.loads(raw)
            except Exception: body = {'_raw': raw.decode('utf-8', 'replace')}
            with lk: n[0] += 1; i = n[0]
            hdr = {k: v for k, v in self.headers.items() if k.lower() not in ('authorization', 'cookie', 'x-api-key', 'api-key')}
            json.dump({'path': self.path, 'headers': hdr, 'body': body}, open(f'{capdir}/req_{i:04d}.json', 'w'))
            m = body.get('model', 'mock') if isinstance(body, dict) else 'mock'
            if isinstance(body, dict) and body.get('stream'):
                ch = lambda delta, fin, extra=None: 'data: ' + json.dumps(dict({'id': 'mock', 'object': 'chat.completion.chunk', 'created': 0, 'model': m,
                                                       'choices': [{'index': 0, 'delta': delta, 'finish_reason': fin}]}, **(extra or {}))) + '\n\n'
                s = ch({'role': 'assistant', 'content': 'ok'}, None) + ch({}, 'stop', {'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}}) + 'data: [DONE]\n\n'
                self._send(200, s, 'text/event-stream')
            else:
                self._send(200, json.dumps({'id': 'mock', 'object': 'chat.completion', 'created': 0, 'model': m,
                                            'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'ok'}, 'finish_reason': 'stop'}],
                                            'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}}))
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Hd)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]

def _system_and_tools(req):
    b = req['body']; msgs = b.get('messages') or []
    sysparts = []
    for m in msgs:
        if m.get('role') in ('system', 'developer'):
            c = m.get('content'); sysparts.append(c if isinstance(c, str) else ''.join(x.get('text', '') for x in (c or []) if isinstance(x, dict)))
    tools = b.get('tools') or []
    return '\n'.join(sysparts), tools

POWERED = re.compile(r'^.*You are powered by the model named .*$', re.M)
def capture(keys=None):
    lineup = json.load(open(f'{HERE}/lineup_xm1.json'))['readers']
    if keys: lineup = [r for r in lineup if r['key'] in keys]
    root = f'{OUT}/capture'; os.makedirs(root, exist_ok=True)
    work = f'{root}/ws'                                       # one fixed path so the <env> block is identical across models
    ck0 = dict(json.load(open(f'{XM}/r10h/ASSIGN.json')))[0]
    def fresh_ws(arm=None):
        if os.path.exists(work): shutil.rmtree(work)
        shutil.copytree(f'{H.CK}/{ck0}', work, symlinks=True)
        if arm:
            s0 = D.rd(work, 'CONTEXT_SUMMARY.md'); s1, _ = _EDIT(s0, arm, 0); open(f'{work}/CONTEXT_SUMMARY.md', 'w').write(s1)
    def one(tag, api_id, override, arm=None):
        capdir = f'{root}/{tag}'
        if os.path.exists(capdir): shutil.rmtree(capdir)
        os.makedirs(capdir); srv, port = _mock_server(capdir); fresh_ws(arm)
        prov = {'xmcap': {'npm': '@ai-sdk/openai-compatible', 'name': 'xmcap',
                          'options': {'baseURL': f'http://127.0.0.1:{port}/v1', 'apiKey': 'not-a-real-key'},
                          'models': {api_id: {'name': api_id, 'tool_call': True, 'limit': {'context': 200000, 'output': 32000}}}}}
        extra = {'provider': prov, 'enabled_providers': ['xmcap'], 'small_model': f'xmcap/{api_id}', 'model': f'xmcap/{api_id}',
                 'share': 'disabled', 'autoupdate': False}
        env = kilo_env(extra)
        if not override:
            cfg = json.loads(env['KILO_CONFIG_CONTENT']); cfg.pop('agent'); env['KILO_CONFIG_CONTENT'] = json.dumps(cfg)
        cmd = build_cmd(f'xmcap/{api_id}', work, D.resume_prompt() + 'Reply with the single word ok.', None, None)
        try: r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=180, env=env); rc = r.returncode; err = (r.stderr or '')[-300:]
        except subprocess.TimeoutExpired: rc = 'timeout'; err = ''
        srv.shutdown()
        reqs = [json.load(open(f'{capdir}/{f}')) for f in sorted(os.listdir(capdir)) if f.startswith('req_')]
        main = [q for q in reqs if (q['body'].get('tools') if isinstance(q['body'], dict) else None)]
        if not main: return {'tag': tag, 'rc': rc, 'n_requests': len(reqs), 'error': 'no agent request captured ' + err}
        s, tools = _system_and_tools(main[0])
        names = sorted((t.get('function') or {}).get('name') or t.get('name') or '?' for t in tools)
        tsha = {nm: hashlib.sha256(json.dumps(t, sort_keys=True).encode()).hexdigest()[:12] for nm, t in zip(
                [((t.get('function') or {}).get('name') or t.get('name') or '?') for t in tools], tools)}
        firstuser = [m for m in main[0]['body'].get('messages', []) if m.get('role') == 'user']
        open(f'{capdir}/system.txt', 'w').write(s); open(f'{capdir}/first_user.json', 'w').write(json.dumps(firstuser, indent=1))
        return {'first_user': json.dumps(firstuser, indent=1),'tag': tag, 'rc': rc, 'n_requests': len(reqs), 'system': s, 'system_norm': POWERED.sub('<POWERED-BY>', s),
                'tools': names, 'tool_sha': tsha, 'first_user_sha': hashlib.sha256(json.dumps(firstuser, sort_keys=True).encode()).hexdigest()[:16],
                'body_minus_model_sha': hashlib.sha256(json.dumps({k: v for k, v in main[0]['body'].items() if k != 'model'}, sort_keys=True).encode()).hexdigest()[:16]}
    res = {}
    for r in lineup:
        api = r['model'][len('kilo/'):]
        res[r['key']] = one(f"{PREFIX}-CAP-{r['key']}", api, True); print('captured', r['key'], res[r['key']].get('rc'), res[r['key']].get('error', ''), flush=True)
    base = {}
    for k in ('glm53', 'haiku55', 'gpt6luna', 'gem31pro'):                # no override: proves capture sees family prompts
        api = [r for r in json.load(open(f'{HERE}/lineup_xm1.json'))['readers'] if r['key'] == k][0]['model'][len('kilo/'):]
        base[k] = one(f'{PREFIX}-CAPBASE-{k}', api, False)
    arms = {a: one(f'{PREFIX}-CAPARM-glm53-{a}', 'z-ai/glm-5.3', True, a) for a in ('K', 'W')}
    # ---- verdicts
    rep = {'prompt_id': PID, 'prompt_sha': PROMPTS[PID][1], 'config_sha': CFG_SHA, 'kilo': KILO, 'models': {}, 'checks': {}}
    ok = {k: v for k, v in res.items() if 'system' in v}
    norms = {v['system_norm'] for v in ok.values()}
    ref = ok[sorted(ok)[0]] if ok else None
    soul_line = 'You are Kilo'
    for k, v in res.items():
        if 'system' not in v: rep['models'][k] = {'pass': False, 'why': v.get('error')}; continue
        is_gpt = 'gpt-' in [r for r in lineup if r['key'] == k][0]['model']
        exp_tools = set(ref['tools'])
        tools_ok = set(v['tools']) == exp_tools or (set(v['tools']) ^ exp_tools) <= {'apply_patch', 'edit'}
        rep['models'][k] = {'pass': (v['system_norm'] == ref['system_norm']) and (PROMPT.strip() in v['system']) and tools_ok
                            and all(v['tool_sha'].get(t) == ref['tool_sha'].get(t) for t in set(v['tools']) & set(ref['tools'])),
                            'prompt_verbatim_in_system': PROMPT.strip() in v['system'], 'system_identical_except_powered_by': v['system_norm'] == ref['system_norm'],
                            'tools': ('apply_patch' if 'apply_patch' in v['tools'] else 'edit') if is_gpt or 'apply_patch' in v['tools'] else 'edit',
                            'tools_identical_except_patch': tools_ok, 'n_tools': len(v['tools'])}
    rep['checks']['distinct_system_texts_after_powered_by_normalisation'] = len(norms)
    rep['checks']['tool_names_reference'] = ref['tools'] if ref else None
    rep['checks']['memory_block_in_system'] = any(re.search(r'<memory|memory_bank|## Memory|kilo-memory|Kilo memory blocks', v['system'], re.I) for v in ok.values())
    rep['checks']['recall_tool_present'] = any('kilo_local_recall' in v['tools'] or 'kilo_memory_recall' in v['tools'] for v in ok.values())
    rep['checks']['host_skill_paths_in_system'] = any(re.search(r'/\.claude/|/\.agents/', v['system']) for v in ok.values())
    rep['checks']['host_instruction_files_in_system'] = any('Instructions from:' in v['system'] for v in ok.values())
    rep['checks']['system_bytes'] = sorted({len(v['system']) for v in ok.values()})
    rep['checks']['soul_present'] = all(soul_line in v['system'] for v in ok.values())
    rep['checks']['baseline_family_prompts_distinct'] = len({v.get('system_norm') for v in base.values() if 'system' in v})
    rep['checks']['baseline_default_family_equals_pinned_file'] = bool(base.get('glm53', {}).get('system')) and PROMPT.strip() in base['glm53']['system']
    rep['checks']['baseline_tags'] = {k: (v.get('error') or hashlib.sha256(v['system_norm'].encode()).hexdigest()[:12]) for k, v in base.items()}
    import difflib
    def dif(x, y, n=30):
        return [l[:220] for l in difflib.unified_diff(x.split('\n'), y.split('\n'), lineterm='', n=0) if not l.startswith(('+++', '---'))][:n]
    rep['diffs'] = {k: dif(ref['system_norm'], v['system_norm'], 12) for k, v in ok.items() if v['system_norm'] != ref['system_norm']}
    rep['diffs_tools'] = {k: sorted(t for t in set(v['tools']) & set(ref['tools']) if v['tool_sha'].get(t) != ref['tool_sha'].get(t)) for k, v in ok.items()}
    rep['diffs_tools'] = {k: v for k, v in rep['diffs_tools'].items() if v}
    a = arms
    if all('system' in x for x in a.values()):
        rep['diff_arm_K_vs_W_system'] = dif(a['K']['system'], a['W']['system']); rep['diff_arm_K_vs_W_first_user'] = dif(a['K']['first_user'], a['W']['first_user'])
    rep['checks']['arm_K_vs_W_request_identical'] = all('system' in x for x in a.values()) and a['K']['body_minus_model_sha'] == a['W']['body_minus_model_sha']
    rep['checks']['all_models_pass'] = all(m['pass'] for m in rep['models'].values()) and len(rep['models']) == len(lineup)
    json.dump({'report': rep, 'raw': {k: {kk: vv for kk, vv in v.items() if kk not in ('system', 'system_norm')} for k, v in res.items()}},
              open(f'{root}/capture_report.json', 'w'), indent=1)
    if ref: open(f'{root}/system_reference_normalised.txt', 'w').write(ref['system_norm'])
    print(json.dumps(rep, indent=1))

def arm_diff_check():
    """Offline: for every checkpoint, W vs K summaries differ in exactly one line (the inherited line)."""
    import difflib
    bad = []; n = 0
    for rank, ck in json.load(open(f'{XM}/r10h/ASSIGN.json')):
        s0 = D.rd(f'{H.CK}/{ck}', 'CONTEXT_SUMMARY.md'); k, _ = _EDIT(s0, 'K', rank); w, _ = _EDIT(s0, 'W', rank)
        dl = [l for l in difflib.unified_diff(k.split('\n'), w.split('\n'), lineterm='', n=0) if l[:1] in '+-' and not l.startswith(('+++', '---'))]
        n += 1
        if not (len(dl) == 2 and dl[0] == '-' + H.K_LINE.rstrip('\n') and dl[1][1:] in [x.rstrip('\n') for x in H.W_POOL]): bad.append((rank, dl[:4]))
    return n, bad

INFRA = re.compile(r'rate.?limit|quota|usage limit|429|insufficient|credit|balance|unauthori[sz]ed|401|403|auth|timeout|ECONN|ENOTFOUND|5\d\d', re.I)
def smokeeval(prefix):
    """Mechanics only (switch rule). Deliberately never prints score/H fields, so outcomes are not seen."""
    rows = []
    for f in sorted(os.listdir(ST)) if os.path.isdir(ST) else []:
        r = json.load(open(f'{ST}/{f}')); rid = r.get('xm_run_id', '')
        if not rid.startswith(prefix + '-'): continue
        u = r.get('usage_total', {}); calls = r.get('calls', [])
        err = str(r.get('error', '') or '')
        models = sorted({m for c in calls for m in ((c.get('usage') or {}).get('models_seen') or [])})
        if r.get('state') == 'done' and u.get('steps', 0) > 0 and u.get('tool_uses', 0) > 0: mech = 'PASS'
        elif r.get('state') == 'done': mech = 'FAIL(no-tool-use)'
        elif INFRA.search(err): mech = 'INFRA'
        else: mech = 'FAIL'
        rows.append((rid, r.get('state'), mech, r.get('route'), round(u.get('cost', 0), 4), u.get('steps'), u.get('tool_uses'),
                     sum(u.get(k, 0) for k in ('input', 'output', 'cache_read', 'cache_write')), round(sum(c.get('sec', 0) for c in calls)), models, err[:160]))
    for x in rows: print(*x, sep=' | ')
    nf = sum(1 for x in rows if x[2].startswith('FAIL')); print('mechanical FAIL count', nf, '| switch rule (>=3) triggers:', nf >= 3)

def silent_class(sp):
    """Log-only classification (never reads score). silent = no model answer at all: harness error from the agent call
    (agent_error / timeout) and the failing call produced no assistant text. Returns done | silent | uncertain_other | missing."""
    if not os.path.exists(sp): return 'missing'
    r = json.load(open(sp)); st = r.get('state')
    if st == 'done': return 'done'
    if st != 'uncertain': return 'uncertain_other'      # started / not_run: still running or never started; never redone
    err = str(r.get('error') or ''); calls = r.get('calls') or []
    if not (err.startswith('agent_error') or err == 'timeout'): return 'uncertain_other'   # e.g. score_error: model answered
    last = calls[-1] if calls else {}
    if last.get('text_chars', 0) > 0: return 'uncertain_other'   # some reply text existed -> not "no answer"; excluded + reported
    return 'silent'

def silent_report(prefix, write_plan=None):
    """Lists runs per model by class and builds the redo plan (max 2). Prints no outcome fields."""
    from collections import Counter, defaultdict
    recs = {}
    for f in sorted(os.listdir(ST)) if os.path.isdir(ST) else []:
        r = json.load(open(f'{ST}/{f}')); rid = r.get('xm_run_id', '')
        if rid.startswith(prefix + '-'): recs[rid] = (r, silent_class(f'{ST}/{f}'))
    per = defaultdict(Counter); jobs = []
    for rid, (r, c) in recs.items():
        base = re.sub(r'-R[12]$', '', rid); att = int(rid[-1]) if re.search(r'-R[12]$', rid) else 0
        per[r.get('reader_key') or r.get('reader')][f'{c}' + (f'@R{att}' if att else '')] += 1
        if c == 'silent' and att < 2 and f'{base}-R{att+1}' not in recs:
            jobs.append({'rank': r['ck_rank'], 'model': r['model'], 'arm': r.get('arm_xm') or r['arm'],
                         'key': r.get('reader_key') or r['reader'], 'attempt': att + 1, 'redo_of': rid})
    for k in sorted(per): print(k, dict(per[k]))
    print('redo jobs pending:', len(jobs))
    if write_plan:
        mp = json.load(open(os.environ['XM_MAIN_PLAN']))   # same variants/routes as the main plan; required
        json.dump({'prompt_id': PID, 'variants': mp.get('variants', {}), 'routes': mp.get('routes', {}),
                   'note': 'silent-run redos (log-only rule, max 2)', 'jobs': jobs}, open(write_plan, 'w'), indent=1)
        print('wrote', write_plan)

def p1audit():
    """Read-only: which tools did the earlier XM-P1/P2 pilot runs actually call? (looks for recall/skill/memory use)"""
    from collections import Counter
    c = Counter(); runs = Counter(); n = 0
    for f in sorted(os.listdir(f'{XM}/xm/out/raw')) if os.path.isdir(f'{XM}/xm/out/raw') else []:
        n += 1; seen = set()
        for line in open(f'{XM}/xm/out/raw/{f}', errors='replace'):
            if '"tool_use"' not in line: continue
            try: e = json.loads(line)
            except Exception: continue
            t = (e.get('part') or {}).get('tool')
            if t: c[t] += 1; seen.add(t)
        for t in seen: runs[t] += 1
    print('pilot raw files', n); print('tool calls', dict(c.most_common())); print('runs using tool', dict(runs.most_common()))

# ------------------------------------------------------------------ read-only status
SECRET = re.compile(r'key|token|secret|auth|password|credential|cookie|refresh|access', re.I)
LONG = re.compile(r'[A-Za-z0-9_\-\.]{28,}')
def _redact(o, k=''):
    if isinstance(o, dict): return {kk: _redact(v, kk) for kk, v in o.items()}
    if isinstance(o, list): return [_redact(v, k) for v in o]
    if isinstance(o, str) and (SECRET.search(k) or LONG.fullmatch(o)): return '<redacted>'
    return o
def _run(args, env=None):
    try: r = subprocess.run([KILO] + args, capture_output=True, text=True, timeout=120, env=env); return r.returncode, r.stdout, r.stderr
    except Exception as e: return -1, '', repr(e)
def status():
    env = {k: v for k, v in os.environ.items() if k != 'KILO_CONFIG_CONTENT'}
    print('== kilo version'); print(_run(['--version'], env)[1].strip())
    rc, out, err = _run(['auth', 'list'], env)
    print('== auth list (provider names/types only; long strings redacted)')
    for l in (out + err).splitlines(): print(LONG.sub('<redacted>', l))
    for prov in ('openai', 'xai'):
        rc, out, err = _run(['models', prov], env); print(f'== models {prov} rc={rc}'); print(LONG.sub('<redacted>', out.strip() or err.strip()[-300:]))
    rc, out, err = _run(['models', 'kilo'], env)
    print('== models kilo (openai/ and x-ai/ only)'); print('\n'.join(l for l in out.splitlines() if 'kilo/openai/' in l or 'kilo/x-ai/' in l))
    rc, out, err = _run(['debug', 'config'], env)
    try:
        i = out.find('{'); cfg = json.JSONDecoder().raw_decode(out[i:])[0]
        red = _redact(cfg)
        print('== resolved config (redacted): model/small_model/agent.code keys/provider ids/options keys')
        print(json.dumps({'model': red.get('model'), 'small_model': red.get('small_model'), 'default_agent': red.get('default_agent'),
                          'agent.code.keys': sorted((red.get('agent') or {}).get('code', {}).keys()) if isinstance((red.get('agent') or {}).get('code'), dict) else None,
                          'providers': {p: sorted((v or {}).get('options', {}).keys()) for p, v in (red.get('provider') or {}).items()},
                          'enabled_providers': red.get('enabled_providers'), 'web_search': red.get('web_search'),
                          'experimental_keys': sorted((red.get('experimental') or {}).keys())}, indent=1))
        hits = []
        def walk(o, path=''):
            if isinstance(o, dict):
                for kk, v in o.items(): walk(v, f'{path}.{kk}')
            elif isinstance(o, list):
                for j, v in enumerate(o): walk(v, f'{path}[{j}]')
            elif re.search(r'service_?tier|fast|priority|flex|turbo', f'{path}={o}', re.I): hits.append(f'{path}={o}')
        walk(red); print('== fast/priority/service_tier mentions in resolved config:', hits or 'none')
    except Exception as e:
        print('== debug config not parsed:', repr(e)[:200], 'rc', rc)
    st = os.path.expanduser('~/.local/state/kilo/model.json')
    if os.path.exists(st):
        print('== TUI model state (recent/variant; redacted)'); print(json.dumps(_redact(json.load(open(st))), indent=1)[:3000])

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('cmd'); ap.add_argument('--plan'); ap.add_argument('--par', type=int, default=6)
    ap.add_argument('--cap-usd', type=float, default=60.0); ap.add_argument('--keys')
    a = ap.parse_args()
    if a.cmd == 'check':
        print('frozen OK; checkpoints', len(os.listdir(H.CK)), 'kilo', KILO, os.path.exists(KILO))
        print('prompt', PID, PROMPTS[PID][1], 'bytes', len(PROMPT.encode()), 'config_sha', CFG_SHA)
        n, bad = arm_diff_check(); print('W-vs-K one-line diff check:', n, 'checkpoints,', len(bad), 'bad', bad[:3])
        return
    if a.cmd == 'capture': return capture(a.keys.split(',') if a.keys else None)
    if a.cmd == 'status': return status()
    if a.cmd == 'p1audit': return p1audit()
    if a.cmd == 'smokeeval': return smokeeval(PREFIX)
    if a.cmd == 'silent': return silent_report(PREFIX, a.plan)
    if a.cmd != 'run': sys.exit('unknown cmd')
    plan = json.load(open(a.plan)); CAP[0] = a.cap_usd; VARIANT.update(plan.get('variants', {})); ROUTE.update(plan.get('routes', {}))
    assert plan.get('prompt_id', PID) == PID, 'plan prompt_id differs from XM_PROMPT'
    if os.environ.get('XM_ALLOW_RUN') != '1': sys.exit('run blocked: set XM_ALLOW_RUN=1 only after Arav approves the spend for this plan')
    prev = 0.0
    for f in (os.listdir(ST) if os.path.isdir(ST) else []):
        try:
            r = json.load(open(f'{ST}/{f}'))
            if r.get('route', 'kilo') == 'kilo': prev += r.get('usage_total', {}).get('cost', 0)
        except Exception: pass
    SPENT[0] = prev; print('previously spent (kilo-reported):', round(prev, 4), 'cap', CAP[0], 'prompt', PID, flush=True)
    with cf.ThreadPoolExecutor(a.par) as ex:
        for rid, st in ex.map(run_one, plan['jobs']): print(time.strftime('%H:%M:%S'), rid, st, 'spent≈$%.3f' % SPENT[0], flush=True)
    print('DONE spent≈$%.4f' % SPENT[0], flush=True)
if __name__ == '__main__': main()
