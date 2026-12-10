import json, random, subprocess, sys, time, urllib.request

ROOT = r'D:/models/Qwen4-35B-A3B'
PY = r'D:/Tools/strata-webui-venv/Scripts/python.exe'
SRC = ROOT + '/strata-batch-gsq.json'
OUT = ROOT + '/prefill-check'
OFFICIAL = ROOT + '/engine-0176'
FORK = ROOT + '/engine-wave32'
base = json.load(open(SRC, encoding='utf-8'))

# fork README-7900XTX.md 的推荐开关表（去掉我们没有的 draft_vocab_en.bin，其余原样）
README_ENV = {
 "STRATA_SPILL_STREAM": "1", "STRATA_ARENA_RAM_WAIT_S": "0", "STRATA_RESIDENT_HEADROOM_GIB": "5",
 "STRATA_QSA_ROWS": "1", "STRATA_VERIFY_QDEDUP": "1", "STRATA_FUSE_HEAD_GR": "1", "STRATA_Q8_INPLACE": "1",
 "STRATA_SERVE_OWN_BUFFERS": "1", "STRATA_EXPDEC": "0", "STRATA_FUSE_DENSE_MMVQ": "1",
 "STRATA_PF_F16": "2", "STRATA_PF_DM16": "1", "STRATA_PF_HCDOWN": "2", "STRATA_PF_FUSED": "1",
 "STRATA_HIPBLASLT_TUNING": FORK + "/tuning/gfx1100-q4lite-hipblaslt-100500.txt",
 "STRATA_ATTN_V3": "1", "STRATA_SELECT_LONG": "1", "STRATA_SELECT_LONG_AT": "16384",
 "STRATA_FUSE_CONVAB": "1", "STRATA_SPEC_COST": "1", "STRATA_SPEC_MIN_P": "0.0", "STRATA_SPEC_PROB": "0",
 "STRATA_SPEC_MAX": "8", "STRATA_SPEC_COUPLED": "1", "STRATA_SPEC_GUMBEL": "1", "STRATA_MTP_HIP_PRIO": "1",
 "STRATA_KV_GROW_FLOOR": "10240", "STRATA_GDN_CHUNKED": "3", "STRATA_GDN_FUSE": "1", "STRATA_HIP_WMMA": "1",
 "STRATA_PA_FAST": "1", "STRATA_SELECT_WMMA": "1", "STRATA_SELECT_F16": "4", "STRATA_MMVF_ROWS": "0",
 "STRATA_GDN_AB_HIP": "1", "STRATA_GDN_BV8": "2", "STRATA_GDN_SPLIT": "8", "STRATA_Q6_PACKED": "0",
 "STRATA_HC_Q8": "1", "STRATA_GR_DOWN_RPW": "1", "STRATA_GR_Q32_G": "1", "STRATA_GR_DOWN_HIP": "2",
 "STRATA_GR_UP_HIP": "5", "STRATA_ROUTER_HIP": "1", "STRATA_ROUTER_FUSE_PLAN": "0",
 "STRATA_EXPERT_GFX11": "3", "STRATA_SH9_HIP": "2", "STRATA_RDNA_MMVQ_WIDE": "3",
 "STRATA_RDNA_IQ4XS_V2": "2", "STRATA_MTP_FUSE_PICK_HIP": "1", "STRATA_MTP_SH9": "1",
 "STRATA_MTP_HC_Q8": "0", "STRATA_MTP_Q8_PACK": "1", "STRATA_MTP_GREEDY_BURST": "1",
 "STRATA_MTP_WINDOW": "2048", "STRATA_MTP_PIPE_MINP": "0", "STRATA_MULTI_BLOCK_ARGMAX": "1",
 "STRATA_VERIFY_ASYNC_SAMPLE": "1", "STRATA_SAMPLER_FAST": "1", "STRATA_HEAD_Q4": "0",
 "STRATA_SUFFIX_V2": "1", "STRATA_SUFFIX_V3": "1", "STRATA_SUFFIX_SHADOW": "1",
 "STRATA_TOPK_WIDE_V2": "2048", "STRATA_TOPK_WIDE_V2_DEC": "1", "STRATA_TOPK_MULTI": "0",
 "STRATA_NH_V2": "2", "STRATA_SCORES_WMMA": "2", "STRATA_PF_FUSE_COMBINE_WRITE": "1",
 "STRATA_HC_UPMIX_XN": "1", "STRATA_PA_PAIR": "1", "STRATA_PF_R_BF16": "1", "STRATA_PF_HC_REGION": "1",
 "STRATA_PF_GDN_F16": "1", "STRATA_PREFILL_WARM_Q4": "1", "STRATA_PF_COMPACT": "1",
 "STRATA_PF_WDDM_YIELD": "20", "STRATA_PREFILL_RING": "16", "STRATA_SELECT_POOL16": "1",
 "STRATA_DF_PLE": "1", "STRATA_PLE_FUSE4": "1", "STRATA_EMB_REUSE_ACCOUNT": "1",
 "STRATA_GDN_PAIR_QKVZ": "1", "STRATA_ROUTER_TOPK_FAST": "1", "STRATA_GDN_OUT_NORM_128": "1",
 "STRATA_VK_DPP": "1",
}

ARMS = [
  ("A", "official 0.1.76, no switches",        OFFICIAL, {}),
  ("B", "official 0.1.76 + RDNA23_EXACT",      OFFICIAL, {"STRATA_RDNA23": "1", "STRATA_RDNA23_EXACT": "1"}),
  ("C", "fork wave32 build, no switches",       FORK,     {}),
  ("D", "fork wave32 build + README switches",  FORK,     README_ENV),
]
PORTS = {"A": 8093, "B": 8094, "C": 8095, "D": 8096}
only = sys.argv[1:] if len(sys.argv) > 1 else None

def make_cfg(tag, engine, env):
    c = json.loads(json.dumps(base))
    c['exe'] = engine + '/strata.exe'
    c['cwd'] = engine
    c['lib_dirs'] = [engine + '/rocm/bin']
    c['vision']['exe'] = engine + '/strata-vision.exe'
    c['env'] = env
    c['log'] = '%s/engine-%s.log' % (OUT, tag)
    p = '%s/cfg-%s.json' % (OUT, tag)
    json.dump(c, open(p, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    return p, c

def kill_port(port):
    try:
        out = subprocess.run(['netstat', '-ano'], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return
    for ln in out.splitlines():
        if (':%d' % port) in ln and 'LISTENING' in ln:
            pid = ln.split()[-1]
            subprocess.run(['taskkill', '/F', '/T', '/PID', pid], capture_output=True, timeout=60)
            print('   killed pid', pid)

def wait_health(port, timeout=600):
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
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def chat(port, key, body):
    req = urllib.request.Request('http://127.0.0.1:%d/v1/chat/completions' % port,
                                 data=json.dumps(body).encode('utf-8'),
                                 headers={'Authorization': 'Bearer ' + key,
                                          'Content-Type': 'application/json'})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=1800) as r:
        return json.load(r), time.time() - t0

random.seed(4242)
WORDS = ('alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau '
         'upsilon phi chi psi omega vector matrix tensor kernel buffer stride cache expert router gate norm '
         'attention context window token prompt decode prefill quant shard layer block stream memory bandwidth '
         'gradient residual activation embedding head projection attention sink checkpoint').split()

def make_text(tokens_target):
    chars = tokens_target * 4
    parts, n = [], 0
    while n < chars:
        w = ' '.join(random.choice(WORDS) for _ in range(random.randint(14, 34)))
        parts.append(w + '.')
        n += len(w) + 1
    return 'Summarise the following notes in one sentence. ' + ' '.join(parts)

PREFILL_SIZES = [11000, 26000]
DECODE_PROMPT = 'Write a Python function that merges two sorted lists. Explain the complexity.'
results = {}

for tag, label, engine, env in ARMS:
    if only and tag not in only:
        continue
    port = PORTS[tag]
    print('=' * 78, flush=True)
    print('ARM %s  %s  port=%d' % (tag, label, port), flush=True)
    cfgp, cfg = make_cfg(tag, engine, env)
    key = cfg['api_key']
    logf = open('%s/webui-%s.log' % (OUT, tag), 'w')
    proc = subprocess.Popen([PY, '-m', 'serve.server', '--engine', 'strata', '--config', cfgp,
                             '--port', str(port)], cwd=ROOT + '/Strata/terminal',
                            stdout=logf, stderr=subprocess.STDOUT)
    ok, waited = wait_health(port)
    print('   health ok=%s after %.0fs' % (ok, waited), flush=True)
    if not ok:
        print('   FAILED; webui log tail:', flush=True)
        print(open('%s/webui-%s.log' % (OUT, tag), encoding='utf-8', errors='replace').read()[-2000:], flush=True)
        try:
            print('   engine log tail:', flush=True)
            print(open('%s/engine-%s.log' % (OUT, tag), encoding='utf-8', errors='replace').read()[-2000:], flush=True)
        except Exception:
            pass
        kill_port(port)
        try: proc.kill()
        except Exception: pass
        subprocess.run(['taskkill', '/F', '/IM', 'strata.exe'], capture_output=True, timeout=60)
        time.sleep(8)
        results[tag] = {'label': label, 'failed': True}
        continue
    try:
        st = status(port, key)
        print('   engine=%s  concurrency=%s  context=%s' % (
            st.get('engine'), st.get('concurrency'), st.get('cache_max_tokens')), flush=True)
    except Exception as e:
        print('   status failed:', e, flush=True)
    try:
        for ln in open('%s/engine-%s.log' % (OUT, tag), encoding='utf-8', errors='replace'):
            low = ln.lower()
            if 'pattn' in low or 'prompt path borrows' in ln or ('expert cache' in low and 'slots' in low) \
               or 'rdna23' in low or 'refus' in low:
                print('   >>', ln.strip()[:180], flush=True)
    except Exception:
        pass
    res = {'label': label, 'failed': False, 'prefill': {}, 'decode': {}}
    for tk in PREFILL_SIZES:
        try:
            out, wall = chat(port, key, {'messages': [{'role': 'user', 'content': make_text(tk)}],
                                          'max_tokens': 8, 'temperature': 0.0, 'stream': False})
        except Exception as e:
            print('   ~%-6d tok: request failed: %s' % (tk, e), flush=True); continue
        time.sleep(1.5)
        t = status(port, key).get('last_timings', {})
        pt = out.get('usage', {}).get('prompt_tokens')
        print('   prefill ~%-6d tok  prompt_tokens=%-7s  %-8s tok/s  wall=%.1fs' % (
            tk, pt, t.get('prompt_per_second'), wall), flush=True)
        res['prefill'][str(tk)] = {'prompt_tokens': pt, 'tok_s': t.get('prompt_per_second')}
    try:
        out, wall = chat(port, key, {'messages': [{'role': 'user', 'content': DECODE_PROMPT}],
                                      'max_tokens': 384, 'temperature': 0.0, 'stream': False})
        time.sleep(1.5)
        t = status(port, key).get('last_timings', {})
        msg = (out.get('choices', [{}])[0].get('message', {}).get('content') or '')
        print('   decode  predicted_n=%s  %s tok/s  draft accepted=%s/%s' % (
            t.get('predicted_n'), t.get('predicted_per_second'),
            t.get('draft_n_accepted'), t.get('draft_n')), flush=True)
        print('   answer head: %s' % msg[:160].replace('\n', ' '), flush=True)
        res['decode'] = {'predicted_n': t.get('predicted_n'), 'tok_s': t.get('predicted_per_second'),
                         'draft_accepted': t.get('draft_n_accepted'), 'draft_n': t.get('draft_n'),
                         'answer_head': msg[:200]}
    except Exception as e:
        print('   decode failed:', e, flush=True)
    results[tag] = res
    kill_port(port)
    try: proc.kill()
    except Exception: pass
    subprocess.run(['taskkill', '/F', '/IM', 'strata.exe'], capture_output=True, timeout=60)
    time.sleep(8)

json.dump(results, open(OUT + '/ab4-results.json', 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
print('DONE', flush=True)
