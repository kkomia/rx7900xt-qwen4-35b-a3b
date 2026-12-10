import json, urllib.request
CFG = r'D:/models/Qwen4-35B-A3B/strata-batch-gsq.json'
KEY = json.load(open(CFG, encoding='utf-8'))['api_key']
req = urllib.request.Request('http://127.0.0.1:8081/v1/status', headers={'Authorization': 'Bearer ' + KEY})
with urllib.request.urlopen(req, timeout=30) as r:
    d = json.load(r)
print(json.dumps(d, indent=1, ensure_ascii=False))
