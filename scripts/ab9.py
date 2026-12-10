import json, os, random, subprocess, sys, threading, time, urllib.request

ROOT = r'D:/models/Qwen4-35B-A3B'
PY = r'D:/Tools/strata-webui-venv/Scripts/python.exe'
SRC = ROOT + '/strata-batch-gsq.json'
OUT = ROOT + '/prefill-check'
PORT = 8104
CTX = 524288
KV = 'int8'
PARALLEL = 2

DECODE_PROMPT = 'Write a Python function that merges two sorted lists. Explain the complexity.'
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


def make_cfg():
    c = json.load(open(SRC, encoding='utf-8'))
    c['parallel'] = PARALLEL
    a = c['args']
    a[a.index('--max-context') + 1] = str(CTX)
    a[a.index('--kv') + 1] = KV
    c['log'] = '%s/engine9.log' % OUT
    p = '%s/cfg9.json' % OUT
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


def chat(port, key, body, timeout=1800):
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


def show_log(tail=30, only_serve=False):
    try:
        lines = open('%s/engine9.log' % OUT, encoding='utf-8', errors='replace').read().splitlines()
    except Exception:
        print('   (no engine log)', flush=True)
        return
    keep = []
    for ln in lines:
        low = ln.lower()
        if only_serve:
            if 'strata serve: prompt' in ln or 'conversation cache' in low or 'kv streaming:' in low:
                keep.append(ln.strip()[:220])
            continue
        if ('kv streaming' in low or 'warning' in low or 'commit:' in low or 'vram free with everything' in low
                or ('expert cache' in low and 'slots' in low) or 'prompt path borrows' in low
                or 'carved' in low or 'pinned ram' in low or 'error' in low or 'refus' in low
                or 'not supported' in low or 'non-finite' in low or 'slot' in low):
            keep.append(ln.strip()[:220])
    for ln in keep[-tail:]:
        print('   >>', ln, flush=True)


cfgp, cfg = make_cfg()
key = cfg['api_key']
logf = open('%s/webui9.log' % OUT, 'w')
proc = subprocess.Popen([PY, '-m', 'serve.server', '--engine', 'strata', '--config', cfgp,
                         '--port', str(PORT)], cwd=ROOT + '/Strata/terminal',
                        stdout=logf, stderr=subprocess.STDOUT)
ok, waited = wait_health(PORT)
print('=' * 78, flush=True)
print('parallel=%d  kv=%s  ctx=%d  health ok=%s after %.0fs' % (PARALLEL, KV, CTX, ok, waited), flush=True)
if not ok:
    print(open('%s/webui9.log' % OUT, encoding='utf-8', errors='replace').read()[-1500:], flush=True)
    show_log()
else:
    try:
        st = status(PORT, key)
        print('   cache_max_tokens=%s  concurrency=%s  ram=%s' % (
            st.get('cache_max_tokens'), st.get('concurrency'), (st.get('machine') or {}).get('ram')), flush=True)
    except Exception as e:
        print('   status failed:', e, flush=True)
    show_log(tail=16)

    def phase(name, jobs):
        print('-' * 78, flush=True)
        print('PHASE %s' % name, flush=True)
        res = {}

        def worker(label, body):
            res[label] = chat(PORT, key, body)

        ts = [threading.Thread(target=worker, args=(l, b)) for l, b in jobs]
        t0 = time.time()
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        print('   phase wall=%.1fs' % (time.time() - t0), flush=True)
        for label in [l for l, _ in jobs]:
            out, wall, err = res.get(label, (None, 0, 'no result'))
            if out is None:
                print('   %-10s FAILED after %.0fs: %s' % (label, wall, err), flush=True)
            else:
                msg = answer_text(out)
                print('   %-10s ok  wall=%.1fs  prompt_tokens=%s  answer: %s' % (
                    label, wall, out.get('usage', {}).get('prompt_tokens'),
                    msg[:120].replace('\n', ' ')), flush=True)
        time.sleep(2.0)
        show_log(tail=14, only_serve=True)

    short = {'messages': [{'role': 'user', 'content': DECODE_PROMPT}],
             'max_tokens': 384, 'temperature': 0.0, 'stream': False}
    if ok:
        phase('1: two short decodes at once',
              [('short-A', dict(short)), ('short-B', dict(short))])
        long_body = {'messages': [{'role': 'user', 'content': HEADER + build(1468879, NEEDLES) + '\n\n' + QUESTION}],
                     'max_tokens': 200, 'temperature': 0.0, 'stream': False}
        phase('2: one 252K prompt + one short decode at once',
              [('long-252K', long_body), ('short-C', dict(short))])

kill_port(PORT)
subprocess.run(['taskkill', '/F', '/IM', 'strata.exe'], capture_output=True, timeout=60)
try:
    os.remove(cfgp)
    print('   removed cfg9.json', flush=True)
except Exception as e:
    print('   could not remove cfg: %s' % e, flush=True)
print('DONE', flush=True)
