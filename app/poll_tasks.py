import sys
import json
import time
import urllib.request

ids = [
    "d16f999d-a028-4ae1-a30f-5cf8f21f9f9a",
    "2cb62453-4773-45b8-864a-e9d4b6cabe47",
]

for tid in ids:
    print('---', tid)
    for i in range(60):
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:8001/api/status/{tid}', timeout=10) as r:
                data = json.load(r)
                st = data.get('status')
                print(i, st, data.get('step'), data.get('progress'))
                if st != 'running':
                    print('RESULT', json.dumps(data, indent=2))
                    break
        except Exception as e:
            print('ERR', type(e).__name__, e)
        time.sleep(2)
