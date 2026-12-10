import json, subprocess, sys, time, urllib.request

ROOT = r'D:/models/Qwen4-35B-A3B'
PY = r'D:/Tools/strata-webui-venv/Scripts/python.exe'
SRC = ROOT + '/strata-batch-gsq.json'
OUT = ROOT + '/prefill-check'
base = json.load(open(SRC, encoding='utf-8'))
base['parallel'] = 1

CANDIDATES = [1048576, 786432, 655360, 524288, 393216, 262144]
PORT = 8101

def make_cfg(tag, max_ctx):
    c = json.loads(json.dumps(base))
    a = c['args']
    a[a.index('--max-context') + 1] = str(max_ctx)
    a[a.index('--kv') + 1] = 'int8'
    c['log'] = '%s/engine6-%s.log' % (OUT, tag)
    p = '%s/cfg6-%s.json' % (OUT, tag)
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

def wait_health(port, timeout=300):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen('http://127.0.0.1:%d/health' % port, timeout=10) as r:
                d = json.load(r)
            if d.get('status') == 'ok' and d.get('loaded'):
                return True, time.time() - t0
        except Exception:
            pass
        time.sleep(3)
    return False, time.time() - t0

def status(port, key):
    req = urllib.request.Request('http://127.0.0.1:%d/v1/status' % port,
                                 headers={'Authorization': 'Bearer ' + key})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def show_log(tag, max_ctx):
    try:
        lines = open('%s/engine6-%s.log' % (OUT, tag), encoding='utf-8', errors='replace').read().splitlines()
    except Exception:
        print('   (no engine log)', flush=True); return
    keep = []
    for ln in lines:
        low = ln.lower()
        if ('kv streaming' in low or 'warning' in low or 'commit:' in low or 'vram free with everything' in low
                or ('expert cache' in low and 'slots' in low) or 'slot session' in low
                or 'prompt path borrows' in low or 'carved' in low or 'pinned ram' in low
                or 'error' in low or 'refus' in low):
            keep.append(ln.strip()[:190])
    for ln in keep[-14:]:
        print('   >>', ln, flush=True)

results = {}
for max_ctx in CANDIDATES:
    tag = str(max_ctx)
    print('=' * 78, flush=True)
    print('ARM %s  parallel=1  --kv int8  --max-context %d' % (tag, max_ctx), flush=True)
    cfgp, cfg = make_cfg(tag, max_ctx)
    key = cfg['api_key']
    logf = open('%s/webui6-%s.log' % (OUT, tag), 'w')
    proc = subprocess.Popen([PY, '-m', 'serve.server', '--engine', 'strata', '--config', cfgp,
                             '--port', str(PORT)], cwd=ROOT + '/Strata/terminal',
                            stdout=logf, stderr=subprocess.STDOUT)
    ok, waited = wait_health(PORT)
    print('   health ok=%s after %.0fs' % (ok, waited), flush=True)
    results[tag] = {'loaded': ok}
    if ok:
        try:
            st = status(PORT, key)
            print('   cache_max_tokens=%s  concurrency=%s  ram=%s' % (
                st.get('cache_max_tokens'), st.get('concurrency'),
                (st.get('machine') or {}).get('ram')), flush=True)
            results[tag]['cache_max_tokens'] = st.get('cache_max_tokens')
        except Exception as e:
            print('   status failed:', e, flush=True)
    show_log(tag, max_ctx)
    if not ok:
        try:
            print('   webui tail:', open('%s/webui6-%s.log' % (OUT, tag), encoding='utf-8',
                                        errors='replace').read()[-900:], flush=True)
        except Exception:
            pass
    kill_port(PORT)
    try: proc.kill()
    except Exception: pass
    subprocess.run(['taskkill', '/F', '/IM', 'strata.exe'], capture_output=True, timeout=60)
    time.sleep(8)

json.dump(results, open(OUT + '/ab6-results.json', 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
print('DONE', flush=True)
