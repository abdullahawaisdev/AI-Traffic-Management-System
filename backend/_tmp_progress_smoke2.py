import json, time, urllib.request
from pathlib import Path

def post_json(url, payload, token):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=120).read().decode())

# login
req = urllib.request.Request('http://127.0.0.1:8000/api/auth/login', data=json.dumps({'username':'operator','password':'Operator@123'}).encode(), headers={'Content-Type':'application/json'})
token = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())['access_token']
print('login ok')

# start image job via multipart is hard with urllib; use requests? not installed. use TestClient against app for smoke of logic
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
r = client.post('/api/auth/login', json={'username':'operator','password':'Operator@123'})
tok = r.json()['access_token']
h={'Authorization': f'Bearer {tok}'}
img = Path(r'../data/uploads/348bd2508d204cc3a8d028dd969e2f10.png')
with open(img,'rb') as f:
    r = client.post('/api/traffic/upload/start', files={'file':('test.png',f,'image/png')}, data={'scene_type':'intersection','video_source':'real','speed_limit':'80','save_traffic_record':'false'}, headers=h)
print('start', r.status_code)
print(r.json())
job=r.json()
# poll
for i in range(60):
    p = client.get('/api/traffic/detection-progress', params={'key': job['progress_key']}, headers=h)
    pj=p.json()
    print('poll', i, pj.get('status'), pj.get('percent'), str(pj.get('message'))[:50])
    if pj.get('status') in ('completed','failed'):
        break
    time.sleep(1)
# finalize
r2 = client.post('/api/traffic/upload/finalize', json={'meta_key': job['meta_key']}, headers=h)
print('finalize', r2.status_code)
if r2.status_code==201:
    b=r2.json(); print('id', b.get('id'), 'total', b.get('total_vehicles'))
else:
    print(r2.text[:500])
