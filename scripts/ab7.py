import json, os, random, subprocess, sys, time, urllib.request

ROOT = r'D:/models/Qwen4-35B-A3B'
PY = r'D:/Tools/strata-webui-venv/Scripts/python.exe'
SRC = ROOT + '/strata-batch-gsq.json'
OUT = ROOT + '/prefill-check'
PORT = 8102

ARMS = {
    'A': {'kv': 'int8', 'ctx': 262144,  'target': 250000,  'label': 'int8  single slot  ctx 262144'},
    'B': {'kv': 'int8', 'ctx': 1048576, 'target': 1000000, 'label': 'int8  single slot  ctx 1048576'},
    'C': {'kv': 'fp16', 'ctx': 262144,  'target': 250000,  'label': 'fp16  single slot  ctx 262144'},
    'D': {'kv': 'int8', 'ctx': 1048576, 'target': 250000,  'label': 'int8  single slot  ctx 1048576 (same 252K prompt as arm A)'},
    'E': {'kv': 'int8', 'ctx': 524288,  'target': 250000,  'label': 'int8  single slot  ctx 524288 (same 252K prompt as arm A)'},
    'F': {'kv': 'int8', 'ctx': 655360,  'target': 250000,  'label': 'int8  single slot  ctx 655360 (same 252K prompt as arm A)'},
    'G': {'kv': 'int8', 'ctx': 786432,  'target': 250000,  'label': 'int8  single slot  ctx 786432 (same 252K prompt as arm A)'},
    'H': {'kv': 'int8', 'ctx': 524288,  'target': 500000,  'label': 'int8  single slot  ctx 524288 with a 500K prompt'},
    'I': {'kv': 'k8v4', 'ctx': 524288,  'target': 250000,  'label': 'k8v4  single slot  ctx 524288 (same 252K prompt as arm E)'},
    'J': {'kv': 'k8v4', 'ctx': 524288,  'target': 500000,  'label': 'k8v4  single slot  ctx 524288 with a 500K prompt'},
}

WORDS = ('alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau '
         'upsilon phi chi psi omega vector matrix tensor kernel buffer stride cache expert router gate norm '
         'attention context window token prompt decode prefill quant shard layer block stream memory bandwidth '
         'gradient residual activation embedding head projection attention sink checkpoint').split()

NEEDLES = [(0.25, 'The maintenance passcode for the Zephyr archive is 8427.'),
           (0.75, 'The passcode for the Halcyon vault is 3915.')]
QUESTION = ('Question: In the notes above, what is the maintenance passcode for the Zephyr archive, and what is '
            'the passcode for the Halcyon vault? Reply with only the two numbers, in that order.')
HEADER = 'Here are some engineering notes.\n\n'


def build(chars, needles):
    random.seed(4242 + chars)
    parts, n = [], 0
    while n < chars:
        w = ' '.join(random.choice(WORDS) for _ in range(random.randint(14, 34)))
        parts.append(w + '.')
        n += len(w) + 1
    for frac, text in needles:
        parts.insert(int(len(parts) * frac), text)
    return ' '.join(parts)


def make_cfg(tag, kv, ctx, prefill):
    c = json.load(open(SRC, encoding='utf-8'))
    c['parallel'] = 1
    a = c['args']
    a[a.index('--max-context') + 1] = str(ctx)
    a[a.index('--kv') + 1] = kv
    if prefill:
        a[a.index('--prefill') + 1] = str(prefill)
    c['log'] = '%s/engine7-%s.log' % (OUT, tag)
    p = '%s/cfg7-%s.json' % (OUT, tag)
    json.dump(c, open(p, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    return p, c


def kill_port(port):
    try:
        out = subprocess.run(['netstat', '-ano'], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return
    for ln in out.splitlines():
        if (':%d' % port) in ln and 'LISTENING' in ln:
            subprocess.run(['taskkill', '/F', '/T', '/PID', ln.split()[-1]], capture_output=True, timeout=60)


def wait_health(port, timeout=900):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen('http://127.0.0.1:%d/health' % port, timeout=10) as r:
                d = json.load(r)
            if d.get('status') == 'ok' and d.get('loaded'):
                return True, time.time() - t0
        except Exception:
            pass
        time.sleep(4)
    return False, time.time() - t0


def status(port, key):
    req = urllib.request.Request('http://127.0.0.1:%d/v1/status' % port,
                                 headers={'Authorization': 'Bearer ' + key})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def chat(port, key, body, timeout=3600):
    req = urllib.request.Request('http://127.0.0.1:%d/v1/chat/completions' % port,
                                 data=json.dumps(body).encode('utf-8'),
                                 headers={'Authorization': 'Bearer ' + key,
                                          'Content-Type': 'application/json'})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r), time.time() - t0, None
    except urllib.error.HTTPError as e:
        return None, time.time() - t0, 'HTTP %s: %s' % (e.code, e.read()[:600].decode('utf-8', 'replace'))
    except Exception as e:
        return None, time.time() - t0, '%s: %s' % (type(e).__name__, e)


def answer_text(out):
    m = (out.get('choices') or [{}])[0].get('message', {})
    return (m.get('content') or '') or (m.get('reasoning_content') or '')


def show_log(tag, tail=26):
    try:
        lines = open('%s/engine7-%s.log' % (OUT, tag), encoding='utf-8', errors='replace').read().splitlines()
    except Exception:
        print('   (no engine log)', flush=True)
        return
    keep = []
    for ln in lines:
        low = ln.lower()
        if ('kv streaming' in low or 'warning' in low or 'commit:' in low or 'vram free with everything' in low
                or ('expert cache' in low and 'slots' in low) or 'prompt path borrows' in low
                or 'carved' in low or 'pinned ram' in low or 'error' in low or 'refus' in low
                or 'tok/s' in low or 'non-finite' in low or 'crash' in low or 'out of memory' in low):
            keep.append(ln.strip()[:200])
    for ln in keep[-tail:]:
        print('   >>', ln, flush=True)


def run_arm(tag, arm, prefill):
    print('=' * 78, flush=True)
    print('ARM %s  %s  kv=%s  prefill=%s  port=%d' % (tag, arm['label'], arm['kv'], prefill or 'config', PORT),
          flush=True)
    cfgp, cfg = make_cfg(tag, arm['kv'], arm['ctx'], prefill)
    key = cfg['api_key']
    logf = open('%s/webui7-%s.log' % (OUT, tag), 'w')
    proc = subprocess.Popen([PY, '-m', 'serve.server', '--engine', 'strata', '--config', cfgp,
                             '--port', str(PORT)], cwd=ROOT + '/Strata/terminal',
                            stdout=logf, stderr=subprocess.STDOUT)
    ok, waited = wait_health(PORT)
    print('   health ok=%s after %.0fs' % (ok, waited), flush=True)
    res = {'tag': tag, 'label': arm['label'], 'kv': arm['kv'], 'ctx': arm['ctx'],
           'prefill_arg': prefill, 'loaded': ok}
    if not ok:
        print('   FAILED; webui tail:', flush=True)
        print(open('%s/webui7-%s.log' % (OUT, tag), encoding='utf-8', errors='replace').read()[-1500:], flush=True)
        show_log(tag)
        return res
    try:
        st = status(PORT, key)
        print('   cache_max_tokens=%s  concurrency=%s  ram=%s' % (
            st.get('cache_max_tokens'), st.get('concurrency'), (st.get('machine') or {}).get('ram')), flush=True)
        res['cache_max_tokens'] = st.get('cache_max_tokens')
    except Exception as e:
        print('   status failed:', e, flush=True)
    show_log(tag, tail=12)

    # calibration: tokens per character on this exact text distribution
    cal = HEADER + build(60000, []) + '\n\n' + QUESTION
    out, wall, err = chat(PORT, key, {'messages': [{'role': 'user', 'content': cal}],
                                      'max_tokens': 8, 'temperature': 0.0, 'stream': False}, timeout=600)
    if out is None:
        print('   calibration failed: %s' % err, flush=True)
        res['error'] = 'calibration: %s' % err
        return res
    ratio = out.get('usage', {}).get('prompt_tokens', 0) / float(len(cal))
    print('   calibration: %d chars -> %s tokens  (%.4f tok/char)' % (
        len(cal), out.get('usage', {}).get('prompt_tokens'), ratio), flush=True)
    time.sleep(1.5)

    chars = int(arm['target'] / ratio)
    content = HEADER + build(chars, NEEDLES) + '\n\n' + QUESTION
    print('   sending %d chars (target ~%d tokens, ctx %d)' % (len(content), arm['target'], arm['ctx']), flush=True)
    t0 = time.time()
    out, wall, err = chat(PORT, key, {'messages': [{'role': 'user', 'content': content}],
                                      'max_tokens': 200, 'temperature': 0.0, 'stream': False})
    if out is None:
        print('   REQUEST FAILED after %.0fs: %s' % (wall, err), flush=True)
        res['error'] = err
        res['wall_s'] = wall
        show_log(tag)
        return res
    time.sleep(2.0)
    try:
        t = status(PORT, key).get('last_timings', {}) or {}
    except Exception:
        t = {}
    pt = out.get('usage', {}).get('prompt_tokens')
    msg = answer_text(out)
    print('   prompt_tokens=%s  wall=%.0fs  timings=%s' % (pt, wall, json.dumps(t, ensure_ascii=False)), flush=True)
    print('   answer: %s' % msg[:300].replace('\n', ' '), flush=True)
    print('   needle 8427 found=%s   needle 3915 found=%s' % ('8427' in msg, '3915' in msg), flush=True)
    res.update({'prompt_tokens': pt, 'wall_s': wall, 'timings': t, 'answer': msg[:600],
                'needle_8427': '8427' in msg, 'needle_3915': '3915' in msg,
                'chars': len(content), 'ratio': ratio})
    show_log(tag)
    return res


args = sys.argv[1:] or ['A', 'B', 'C']
for spec in args:
    name, _, pf = spec.partition(':')
    tag = spec.replace(':', '-')
    arm = ARMS[name]
    try:
        res = run_arm(tag, arm, int(pf) if pf else None)
    except Exception as e:
        print('   arm crashed: %s: %s' % (type(e).__name__, e), flush=True)
        res = {'tag': tag, 'error': '%s: %s' % (type(e).__name__, e)}
    json.dump(res, open('%s/ab7-%s.json' % (OUT, tag), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    kill_port(PORT)
    try:
        proc = None
    except Exception:
        pass
    subprocess.run(['taskkill', '/F', '/IM', 'strata.exe'], capture_output=True, timeout=60)
    try:
        os.remove('%s/cfg7-%s.json' % (OUT, tag))
        print('   removed cfg7-%s.json' % tag, flush=True)
    except Exception as e:
        print('   could not remove cfg: %s' % e, flush=True)
    time.sleep(8)

print('DONE', flush=True)
