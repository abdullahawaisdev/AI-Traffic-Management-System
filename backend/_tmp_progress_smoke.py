import json, time, os, sys
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
r = client.post('/api/auth/login', json={'username':'operator','password':'Operator@123'})
print('login', r.status_code)
assert r.status_code == 200
token = r.json()['access_token']
headers = {'Authorization': f'Bearer {token}'}

img_path = r'..\\data\\uploads\\348bd2508d204cc3a8d028dd969e2f10.png'
with open(img_path,'rb') as f:
    files = {'file': ('test.png', f, 'image/png')}
    form = {'scene_type':'intersection','video_source':'real','speed_limit':'80','save_traffic_record':'false'}
    r = client.post('/api/traffic/upload/start', files=files, data=form, headers=headers)
print('start', r.status_code)
print(r.text[:400])
assert r.status_code == 200
job = r.json()
key = job['progress_key']
meta = job['meta_key']

for i in range(120):
    p = client.get('/api/traffic/detection-progress', params={'key': key}, headers=headers)
    pj = p.json()
    print('poll', i, p.status_code, pj.get('status'), pj.get('percent'), str(pj.get('message'))[:80])
    if pj.get('status') in ('completed','failed'):
        break
    time.sleep(1)

assert pj.get('status') == 'completed', pj

r = client.post('/api/traffic/upload/finalize', json={'meta_key': meta}, headers=headers)
print('finalize', r.status_code)
print(r.text[:500])
assert r.status_code == 201
body = r.json()
print('detection_id', body.get('id'), 'total', body.get('total_vehicles'))
