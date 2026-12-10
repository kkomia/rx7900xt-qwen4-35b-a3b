# -*- coding: utf-8 -*-
"""Standard serving metrics against the local Strata endpoint (single slot, concurrency 1).

Reports the usual LLM-serving metrics: TTFT, TPOT, ITL (chunk granularity), end-to-end
request latency, output token throughput, request throughput, plus the engine's own
prompt/decode rates.  Reads the API key from the local config and never prints it.
"""
import json, random, statistics, sys, time, urllib.request

CFG = r'D:/models/Qwen4-35B-A3B/strata-batch-gsq.json'
BASE = 'http://127.0.0.1:8081'
OUT = sys.argv[1] if len(sys.argv) > 1 else r'D:/models/Qwen4-35B-A3B/bench/metrics-results.json'

_cfg = json.load(open(CFG, encoding='utf-8'))
KEY = _cfg['api_key']
MODEL = _cfg['model_name']

WORDS = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau "
         "upsilon phi chi psi omega vector matrix tensor kernel buffer stride cache expert router gate norm "
         "attention context window token prompt decode prefill quant shard layer block stream memory bandwidth "
         "gradient residual activation embedding head projection checkpoint").split()

SCENARIOS = [(512, 256), (2048, 256), (8192, 256), (16384, 256), (2048, 1024)]
WARMUP = 1
RUNS = 5


def make_text(tokens_target, salt=0):
    random.seed(4242 + tokens_target + salt)
    chars = tokens_target * 4
    parts, n = [], 0
    while n < chars:
        w = ' '.join(random.choice(WORDS) for _ in range(random.randint(14, 34)))
        parts.append(w + '.')
        n += len(w) + 1
    return ' '.join(parts)


def pct(vals, p):
    s = sorted(vals)
    k = (len(s) - 1) * p / 100.0
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)


def stats(vals, nd=3):
    if not vals:
        return {}
    return {'avg': round(statistics.mean(vals), nd), 'min': round(min(vals), nd), 'max': round(max(vals), nd),
            'p50': round(pct(vals, 50), nd), 'p90': round(pct(vals, 90), nd), 'p99': round(pct(vals, 99), nd),
            'std': round(statistics.pstdev(vals), nd) if len(vals) > 1 else 0.0, 'n': len(vals)}


def status():
    req = urllib.request.Request(BASE + '/v1/status', headers={'Authorization': 'Bearer ' + KEY})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def one_request(isl, osl):
    # a unique text per request: an identical prompt is served from the conversation cache,
    # which makes TTFT measure the cache lookup instead of prefill
    text = make_text(isl, salt=random.SystemRandom().randint(1, 10 ** 9))
    body = {'model': MODEL,
            'messages': [{'role': 'user', 'content': text + '\n\nSummarise the text above in detail.'}],
            'max_tokens': osl, 'temperature': 0.0, 'stream': True,
            'stream_options': {'include_usage': True}}
    req = urllib.request.Request(BASE + '/v1/chat/completions', data=json.dumps(body).encode('utf-8'),
                                 headers={'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json'})
    t0 = time.perf_counter()
    stamps, usage, timings, finish, nchunks = [], None, None, None, 0
    with urllib.request.urlopen(req, timeout=1800) as r:
        for raw in r:
            line = raw.decode('utf-8', 'replace').strip()
            if not line or line.startswith(':') or not line.startswith('data: '):
                continue
            payload = line[6:]
            if payload == '[DONE]':
                break
            try:
                c = json.loads(payload)
            except Exception:
                continue
            now = time.perf_counter()
            ch = c.get('choices') or []
            if ch:
                d = ch[0].get('delta') or {}
                txt = (d.get('content') or '') + (d.get('reasoning_content') or '')
                if txt:
                    stamps.append(now)
                    nchunks += 1
                if ch[0].get('finish_reason'):
                    finish = ch[0]['finish_reason']
            if c.get('usage'):
                usage = c['usage']
            if c.get('timings'):
                timings = c['timings']
    t_end = time.perf_counter()
    out_tokens = (usage or {}).get('completion_tokens') or 0
    in_tokens = (usage or {}).get('prompt_tokens') or 0
    ttft = (stamps[0] - t0) if stamps else None
    e2e = t_end - t0
    itl = [stamps[i] - stamps[i - 1] for i in range(1, len(stamps))]
    tpot = (e2e - ttft) / (out_tokens - 1) if out_tokens > 1 and ttft is not None else None
    return {'ttft_ms': ttft * 1000 if ttft is not None else None,
            'e2e_s': e2e,
            'itl_ms': [x * 1000 for x in itl],
            'tpot_ms': tpot * 1000 if tpot is not None else None,
            'decode_tps': (out_tokens - 1) / (e2e - ttft) if out_tokens > 1 and ttft is not None else None,
            'prompt_tokens': in_tokens, 'completion_tokens': out_tokens,
            'chunks': nchunks, 'finish': finish, 'timings': timings}


def main():
    st = status()
    print('engine %s | loaded %s | context %s | concurrency %s' % (
        st.get('engine'), st.get('loaded'), st.get('cache_max_tokens'), st.get('concurrency')), flush=True)
    report = {'base': BASE, 'model': MODEL, 'concurrency': 1, 'runs': RUNS, 'warmup': WARMUP,
              'engine': st.get('engine'), 'context': st.get('cache_max_tokens'), 'scenarios': []}
    for isl, osl in SCENARIOS:
        for _ in range(WARMUP):
            one_request(isl, osl)
        runs = [one_request(isl, osl) for _ in range(RUNS)]
        ttft = [r['ttft_ms'] for r in runs if r['ttft_ms'] is not None]
        tpot = [r['tpot_ms'] for r in runs if r['tpot_ms'] is not None]
        e2e = [r['e2e_s'] for r in runs]
        dec = [r['decode_tps'] for r in runs if r['decode_tps'] is not None]
        itl = [x for r in runs for x in r['itl_ms']]
        out_tok = sum(r['completion_tokens'] for r in runs)
        in_tok = [r['prompt_tokens'] for r in runs]
        wall = sum(e2e)
        eng_prompt = [r['timings'].get('prompt_per_second') for r in runs if r.get('timings') and r['timings'].get('prompt_per_second')]
        eng_dec = [r['timings'].get('predicted_per_second') for r in runs if r.get('timings') and r['timings'].get('predicted_per_second')]
        scen = {'isl_target': isl, 'osl_target': osl,
                'prompt_tokens': stats(in_tok, 1), 'completion_tokens': stats([r['completion_tokens'] for r in runs], 1),
                'ttft_ms': stats(ttft, 1), 'tpot_ms': stats(tpot, 3), 'itl_chunk_ms': stats(itl, 3),
                'e2e_s': stats(e2e, 3), 'decode_tps': stats(dec, 1),
                'output_throughput_tps': round(out_tok / wall, 1) if wall else None,
                'request_throughput_rps': round(len(runs) / wall, 3) if wall else None,
                'chunks_per_request': stats([r['chunks'] for r in runs], 1),
                'engine_prompt_tps': stats(eng_prompt, 1), 'engine_decode_tps': stats(eng_dec, 1),
                'finish': [r['finish'] for r in runs]}
        report['scenarios'].append(scen)
        print('\n=== ISL %d / OSL %d ===' % (isl, osl), flush=True)
        print('  prompt tokens  : %s' % scen['prompt_tokens'].get('avg'))
        print('  output tokens  : %s' % scen['completion_tokens'].get('avg'))
        print('  TTFT ms        : avg %s  p50 %s  p90 %s  p99 %s  max %s' % (
            scen['ttft_ms'].get('avg'), scen['ttft_ms'].get('p50'), scen['ttft_ms'].get('p90'),
            scen['ttft_ms'].get('p99'), scen['ttft_ms'].get('max')))
        print('  TPOT ms        : avg %s  p50 %s  p90 %s  p99 %s' % (
            scen['tpot_ms'].get('avg'), scen['tpot_ms'].get('p50'), scen['tpot_ms'].get('p90'), scen['tpot_ms'].get('p99')))
        print('  ITL(chunk) ms  : avg %s  p50 %s  p90 %s  p99 %s' % (
            scen['itl_chunk_ms'].get('avg'), scen['itl_chunk_ms'].get('p50'),
            scen['itl_chunk_ms'].get('p90'), scen['itl_chunk_ms'].get('p99')))
        print('  e2e s          : avg %s  max %s' % (scen['e2e_s'].get('avg'), scen['e2e_s'].get('max')))
        print('  decode tok/s   : avg %s  min %s' % (scen['decode_tps'].get('avg'), scen['decode_tps'].get('min')))
        print('  out throughput : %s tok/s   req throughput %s req/s' % (
            scen['output_throughput_tps'], scen['request_throughput_rps']))
        print('  chunks/req     : %s   engine prompt %s tok/s  engine decode %s tok/s' % (
            scen['chunks_per_request'].get('avg'), scen['engine_prompt_tps'].get('avg'),
            scen['engine_decode_tps'].get('avg')))
        print('  finish         : %s' % scen['finish'], flush=True)
    json.dump(report, open(OUT, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    print('\nwrote %s' % OUT)


if __name__ == '__main__':
    main()
