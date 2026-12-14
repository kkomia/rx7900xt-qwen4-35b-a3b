import json, time, urllib.request
CFG = r'D:/models/Qwen4-35B-A3B/strata-batch-gsq.json'
FIXTURES = r'D:/models/Qwen4-35B-A3B/rx7900xt-qwen4-35b-a3b/fixtures'
KEY = json.load(open(CFG, encoding='utf-8'))['api_key']
BASE = 'http://127.0.0.1:8081'
def status():
    req = urllib.request.Request(BASE + '/v1/status', headers={'Authorization': 'Bearer ' + KEY})
    with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
def chat(body):
    req = urllib.request.Request(BASE + '/v1/chat/completions', data=json.dumps(body).encode('utf-8'),
        headers={'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=900) as r: return json.load(r)
st = status()
print('engine version :', st.get('engine'))
print('loaded         :', st.get('loaded'))
print('context        :', st.get('cache_max_tokens'))
print('concurrency    :', st.get('concurrency'))
print('vision         :', st.get('vision'))
print()
print('--- decode check (code prompt, 384 tokens) ---')
code_prompt = open(FIXTURES + '/prompt_code.txt', encoding='utf-8').read().strip()
out = chat({'messages': [{'role': 'user', 'content': 'Write a Python function that merges two sorted lists. Explain the complexity.'}],
            'max_tokens': 384, 'temperature': 0.0, 'stream': False})
time.sleep(1.5)
t = status().get('last_timings', {})
print('predicted_n=%s  predicted_per_second=%s  draft accepted=%s/%s' % (
    t.get('predicted_n'), t.get('predicted_per_second'), t.get('draft_n_accepted'), t.get('draft_n')))
print()
print('--- vision check (four quadrants) ---')
try:
    vr = json.load(open(FIXTURES + '/vision-request.json', encoding='utf-8'))
    out = chat(vr)
    msg = out.get('choices', [{}])[0].get('message', {})
    print('vision answer:', (msg.get('content') or '')[:200])
except Exception as e:
    print('vision failed:', e)
