import json, random, time, urllib.request

CFG = r'D:/models/Qwen4-35B-A3B/strata-batch-gsq.json'
FIXTURES = r'D:/models/Qwen4-35B-A3B/rx7900xt-qwen4-35b-a3b/fixtures'
KEY = json.load(open(CFG, encoding='utf-8'))['api_key']
BASE = 'http://127.0.0.1:8081'

def status():
    req = urllib.request.Request(BASE + '/v1/status', headers={'Authorization': 'Bearer ' + KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def chat(body):
    req = urllib.request.Request(BASE + '/v1/chat/completions', data=json.dumps(body).encode('utf-8'),
                                 headers={'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=1800) as r:
        return json.load(r)

def answer_text(out):
    m = out.get('choices', [{}])[0].get('message', {})
    return (m.get('content') or '') or (m.get('reasoning_content') or '')

WORDS = ('alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau '
         'upsilon phi chi psi omega vector matrix tensor kernel buffer stride cache expert router gate norm '
         'attention context window token prompt decode prefill quant shard layer block stream memory bandwidth '
         'gradient residual activation embedding head projection attention sink checkpoint').split()

def make_text(tokens_target):
    random.seed(4242 + tokens_target)
    chars = tokens_target * 4
    parts, n = [], 0
    while n < chars:
        w = ' '.join(random.choice(WORDS) for _ in range(random.randint(14, 34)))
        parts.append(w + '.')
        n += len(w) + 1
    return 'Summarise the following notes in one sentence. ' + ' '.join(parts)

st = status()
print('engine version :', st.get('engine'))
print('loaded         :', st.get('loaded'))
print('context        :', st.get('cache_max_tokens'))
print('concurrency    :', st.get('concurrency'))
print('vision         :', st.get('vision'))
print()

print('--- decode (384 tokens) ---')
out = chat({'messages': [{'role': 'user', 'content': 'Write a Python function that merges two sorted lists. Explain the complexity.'}],
            'max_tokens': 384, 'temperature': 0.0, 'stream': False})
time.sleep(1.5)
t = status().get('last_timings', {})
print('predicted_n=%s  predicted_per_second=%s  draft accepted=%s/%s' % (
    t.get('predicted_n'), t.get('predicted_per_second'), t.get('draft_n_accepted'), t.get('draft_n')))
print('answer head:', answer_text(out)[:150].replace('\n', ' '))
print()

print('--- prefill (same prompt as the A/B runs) ---')
for tk in (11000, 26000):
    out = chat({'messages': [{'role': 'user', 'content': make_text(tk)}],
                'max_tokens': 8, 'temperature': 0.0, 'stream': False})
    time.sleep(1.5)
    t = status().get('last_timings', {})
    print('  target %-6d  prompt_tokens=%-7s  %s tok/s' % (
        tk, out.get('usage', {}).get('prompt_tokens'), t.get('prompt_per_second')))
print()

print('--- vision (four quadrants) ---')
try:
    vr = json.load(open(FIXTURES + '/vision-request.json', encoding='utf-8'))
    out = chat(vr)
    print('vision answer:', answer_text(out)[:200].replace('\n', ' '))
except Exception as e:
    print('vision failed:', e)
