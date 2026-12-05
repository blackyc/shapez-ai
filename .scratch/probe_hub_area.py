import json, sys, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=60):
    body = json.dumps({'action':action,'params':params or {},'timeout':timeout}).encode()
    req = urllib.request.Request('http://127.0.0.1:8765/api/rpc', data=body, headers={'Content-Type':'application/json'}, method='POST')
    r = json.loads(op.open(req, timeout=timeout).read()).get('result')
    while isinstance(r, dict) and set(r.keys()) <= {'success','result'} and 'result' in r:
        r = r['result']
    return r
st = rpc('get_game_state')
ents = st.get('entities') or []
g = st.get('goal') or {}
print('level', st.get('level'), g.get('shape'), g.get('delivered'), '/', g.get('required'), 'ents', len(ents), 'rev', st.get('revision'))
near = [(e['x'], e['y'], e['building'], e.get('rotation'), e.get('rotationVariant')) for e in ents if -4 <= e['x'] <= 3 and -4 <= e['y'] <= 3]
print('near hub:', near)
from collections import Counter
print('buildings:', dict(Counter(e['building'] for e in ents)))
