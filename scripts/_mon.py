import json, sys, urllib.request
cfg_path = sys.argv[1]
port = int(sys.argv[2])
key = json.load(open(cfg_path, encoding='utf-8'))['api_key']
req = urllib.request.Request('http://127.0.0.1:%d/v1/status' % port,
                             headers={'Authorization': 'Bearer ' + key})
with urllib.request.urlopen(req, timeout=60) as r:
    d = json.load(r)
out = {'machine': d.get('machine'), 'concurrency': d.get('concurrency'),
       'cache_max_tokens': d.get('cache_max_tokens'), 'last_timings': d.get('last_timings')}
print(json.dumps(out, ensure_ascii=False))
