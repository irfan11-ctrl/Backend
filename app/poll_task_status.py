import time
import urllib.request
import json

task_ids = [
    '902942e3-2819-4e14-9d82-5e47c7ec32e6',
    '8aeb4a3e-bbca-40d0-ba80-28704663f3c5',
]
for task_id in task_ids:
    print('Polling', task_id)
    for i in range(20):
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:8001/api/status/{task_id}', timeout=30) as res:
                data = json.loads(res.read().decode('utf-8'))
                print(i, data.get('step'), data.get('status'), data.get('progress'))
                if data.get('status') in ('completed', 'failed') or data.get('progress') >= 100:
                    break
        except Exception as e:
            print('poll error', e)
        time.sleep(5)
    print('done')
