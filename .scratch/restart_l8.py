import json, sys, time, urllib.request
sys.path.insert(0,'shapez-ai/python')
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def http(path, body=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request('http://127.0.0.1:8765'+path, data=data, headers={'Content-Type':'application/json'}, method='POST' if data else 'GET')
    return json.loads(op.open(req, timeout=timeout).read())
def rpc(action, params=None, timeout=60):
    env = http('/api/rpc', {'action':action,'params':params or {},'timeout':timeout})
    r = env.get('result')
    while isinstance(r, dict) and set(r.keys()) <= {'success','result'} and 'result' in r:
        r = r['result']
    return r
st = rpc('get_game_state')
ents = st.get('entities') or []
coords = [{'x': int(e['x']), 'y': int(e['y'])} for e in ents if e.get('building') not in ('hub','SkHubBuilding')]
print('clear', len(coords), rpc('delete_batch', {'coords': coords, 'force': True}) if coords else 'nothing')
print('resume:', http('/api/pause', {'paused': False}))
for i in range(4):
    time.sleep(10)
    s = rpc('get_game_state'); g = s.get('goal') or {}
    print(f"t+{(i+1)*10}s level={s.get('level')} {g.get('shape')} {g.get('delivered')}/{g.get('required')} ents={len(s.get('entities') or [])}")
