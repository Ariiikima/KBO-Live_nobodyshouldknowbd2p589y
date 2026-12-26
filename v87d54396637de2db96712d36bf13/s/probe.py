import gzip, json, os, time, urllib.error, urllib.request
from box import HERE, seal

out = []
for u in json.load(open(os.path.join(HERE, 'probe.json'))):
    try:
        r = urllib.request.Request(u, headers={'User-Agent': 'personal-price-notes/1.0', 'Accept-Language': 'ko'})
        with urllib.request.urlopen(r, timeout=30) as f:
            out.append({'u': u, 's': f.status, 'b': f.read().decode('utf-8', 'replace')})
    except urllib.error.HTTPError as e:
        out.append({'u': u, 's': e.code, 'b': e.read()[:3000].decode('utf-8', 'replace')})
    except Exception as e:
        out.append({'u': u, 's': 0, 'b': repr(e)})
    print(out[-1]['s'])
    if out[-1]['s'] in (403, 429):
        break
    time.sleep(4)
open(os.path.join(HERE, 'probe.bin'), 'wb').write(seal(gzip.compress(json.dumps(out).encode())))
