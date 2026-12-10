import json, os, random, subprocess, sys, time, urllib.request

ROOT = r'D:/models/Qwen4-35B-A3B'
PY = r'D:/Tools/strata-webui-venv/Scripts/python.exe'
SRC = ROOT + '/strata-batch-gsq.json'
OUT = ROOT + '/prefill-check'
PORT = 8103
CTX = 524288

DECODE_PROMPT = 'Write a Python function that merges two sorted lists. Explain the complexity.'
WORDS = ('alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau '
         'upsilon phi chi psi omega vector matrix tensor kernel buffer stride cache expert router gate norm '
         'attention context window token prompt decode prefill quant shard layer block stream memory bandwidth '
         'gradient residual activation embedding head projection attention sink checkpoint').split()


def make_short_text(chars):
    random.seed(777)
    parts, n = [], 0
    while n < chars:
        w = ' '.join(random.choice(WORDS) for _ in range(random.randint(14, 34)))
        parts.append(w + '.')
        n += len(w) + 1
    return 'Summarise the following notes in one sentence. ' + ' '.join(parts)


def make_cfg(tag, kv):
    c = json.load(open(SRC, encoding='utf-8'))
    c['parallel'] = 1
    a = c['args']
    a[a.index('--max-context') + 1] = str(CTX)
    a[a.index('--kv') + 1] = kv
    c['log'] = '%s/engine8-%s.log' % (OUT, tag)
    p = '%s/cfg8-%s.json' % (OUT, tag)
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


def chat(port, key, body, timeout=900):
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


def show_log(tag, tail=20):
    try:
        lines = open('%s/engine8-%s.log' % (OUT, tag), encoding='utf-8', errors='replace').read().splitlines()
    except Exception:
        print('   (no engine log)', flush=True)
        return
    keep = []
    for ln in lines:
        low = ln.lower()
        if ('kv streaming' in low or 'warning' in low or 'commit:' in low or 'vram free with everything' in low
                or ('expert cache' in low and 'slots' in low) or 'prompt path borrows' in low
                or 'carved' in low or 'pinned ram' in low or 'error' in low or 'refus' in low
                or 'not supported' in low or 'tok/s' in low or 'non-finite' in low):
            keep.append(ln.strip()[:200])
    for ln in keep[-tail:]:
        print('   >>', ln, flush=True)


def run_arm(kv):
    tag = kv.replace('_', '')
    print('=' * 78, flush=True)
    print('ARM kv=%s  ctx=%d  parallel=1  port=%d' % (kv, CTX, PORT), flush=True)
    cfgp, cfg = make_cfg(tag, kv)
    key = cfg['api_key']
    logf = open('%s/webui8-%s.log' % (OUT, tag), 'w')
    proc = subprocess.Popen([PY, '-m', 'serve.server', '--engine', 'strata', '--config', cfgp,
                             '--port', str(PORT)], cwd=ROOT + '/Strata/terminal',
                            stdout=logf, stderr=subprocess.STDOUT)
    ok, waited = wait_health(PORT)
    print('   health ok=%s after %.0fs' % (ok, waited), flush=True)
    res = {'kv': kv, 'ctx': CTX, 'loaded': ok}
    if not ok:
        print('   FAILED; webui tail:', flush=True)
        print(open('%s/webui8-%s.log' % (OUT, tag), encoding='utf-8', errors='replace').read()[-1500:], flush=True)
        show_log(tag)
        return res, cfgp, tag
    try:
        st = status(PORT, key)
        print('   cache_max_tokens=%s  concurrency=%s  ram=%s' % (
            st.get('cache_max_tokens'), st.get('concurrency'), (st.get('machine') or {}).get('ram')), flush=True)
        res['cache_max_tokens'] = st.get('cache_max_tokens')
        res['ram'] = (st.get('machine') or {}).get('ram')
    except Exception as e:
        print('   status failed:', e, flush=True)
    show_log(tag, tail=12)

    # 1) short prompt, long decode
    for i in (1, 2):
        out, wall, err = chat(PORT, key, {'messages': [{'role': 'user', 'content': DECODE_PROMPT}],
                                          'max_tokens': 384, 'temperature': 0.0, 'stream': False})
        if out is None:
            print('   decode request %d failed: %s' % (i, err), flush=True)
            res['decode_error'] = err
            break
        time.sleep(1.5)
        t = status(PORT, key).get('last_timings', {}) or {}
        msg = answer_text(out)
        print('   decode run%d  prompt_n=%s %s tok/s | predicted_n=%s %s tok/s | drafts %s/%s | wall=%.1fs' % (
            i, t.get('prompt_n'), t.get('prompt_per_second'), t.get('predicted_n'),
            t.get('predicted_per_second'), t.get('draft_n_accepted'), t.get('draft_n'), wall), flush=True)
        print('   answer head: %s' % msg[:120].replace('\n', ' '), flush=True)
        res['decode_run%d' % i] = {'timings': t, 'answer_head': msg[:200]}

    # 2) ~3K token prompt, tiny decode, for a steadier prefill number
    out, wall, err = chat(PORT, key, {'messages': [{'role': 'user', 'content': make_short_text(16000)}],
                                      'max_tokens': 8, 'temperature': 0.0, 'stream': False})
    if out is None:
        print('   prefill request failed: %s' % err, flush=True)
        res['prefill_error'] = err
    else:
        time.sleep(1.5)
        t = status(PORT, key).get('last_timings', {}) or {}
        print('   prefill ~3K  prompt_n=%s  %s tok/s  wall=%.1fs' % (
            t.get('prompt_n'), t.get('prompt_per_second'), wall), flush=True)
        res['prefill'] = {'timings': t, 'prompt_tokens': out.get('usage', {}).get('prompt_tokens')}
    show_log(tag)
    return res, cfgp, tag


for kv in (sys.argv[1:] or ['int8', 'k8v4', 'q4_0']):
    try:
        res, cfgp, tag = run_arm(kv)
    except Exception as e:
        print('   arm crashed: %s: %s' % (type(e).__name__, e), flush=True)
        res, cfgp, tag = {'kv': kv, 'error': '%s: %s' % (type(e).__name__, e)}, None, kv.replace('_', '')
    json.dump(res, open('%s/ab8-%s.json' % (OUT, tag), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    kill_port(PORT)
    subprocess.run(['taskkill', '/F', '/IM', 'strata.exe'], capture_output=True, timeout=60)
    if cfgp:
        try:
            os.remove(cfgp)
            print('   removed cfg8-%s.json' % tag, flush=True)
        except Exception as e:
            print('   could not remove cfg: %s' % e, flush=True)
    time.sleep(8)

print('DONE', flush=True)
