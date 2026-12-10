
import json, random, time, urllib.request

CFG = r'D:/models/Qwen4-35B-A3B/strata-batch-gsq.json'
KEY = json.load(open(CFG, encoding='utf-8'))['api_key']
BASE = 'http://127.0.0.1:8081'

def get_status():
    req = urllib.request.Request(BASE + '/v1/status', headers={'Authorization': 'Bearer ' + KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def send(text):
    body = json.dumps({
        'messages': [{'role': 'user', 'content': text}],
        'max_tokens': 8, 'temperature': 0.0, 'stream': False,
    }).encode('utf-8')
    req = urllib.request.Request(BASE + '/v1/chat/completions', data=body, headers={
        'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json'})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        out = json.load(r)
    return out, time.time() - t0

random.seed(1234)
WORDS = ('alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau '
         'upsilon phi chi psi omega vector matrix tensor kernel buffer stride cache expert router gate norm '
         'attention context window token prompt decode prefill quant shard layer block stream memory bandwidth').split()

def make_text(chars):
    parts = []
    n = 0
    while n < chars:
        w = ' '.join(random.choice(WORDS) for _ in range(random.randint(12, 30)))
        parts.append(w + '.')
        n += len(w) + 1
    return 'Summarise the following notes in one sentence. ' + ' '.join(parts)

for label, chars in (('~2K tok', 8000), ('~8K tok', 32000), ('~24K tok', 96000)):
    text = make_text(chars)
    st = get_status()
    before = st.get('last_timings', {})
    out, wall = send(text)
    time.sleep(1.0)
    st = get_status()
    t = st.get('last_timings', {})
    usage = out.get('usage', {})
    print('%-10s chars=%-7d wall=%6.2fs  prompt_tokens=%-7s cached=%-7s prompt_ms=%-9s prompt_per_second=%-8s' % (
        label, chars, wall, usage.get('prompt_tokens'), usage.get('prompt_tokens_details', {}).get('cached_tokens'),
        t.get('prompt_ms'), t.get('prompt_per_second')))
    print('           cache_n=%s prompt_n=%s predicted_n=%s' % (t.get('cache_n'), t.get('prompt_n'), t.get('predicted_n')))

