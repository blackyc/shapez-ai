import json, sys, urllib.request
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=60):
    body = json.dumps({'action': action, 'params': params or {}, 'timeout': timeout}).encode()
    req = urllib.request.Request('http://127.0.0.1:8765/api/rpc', body, {'Content-Type': 'application/json'})
    r = json.loads(op.open(req, timeout=timeout+10).read()).get('result')
    while isinstance(r, dict) and set(r.keys()) <= {'success','result'} and 'result' in r:
        r = r['result']
    return r

st = rpc('get_game_state')
print('level', st['level'], 'delivered', st['goal']['delivered'], '/', st['goal']['required'])
print('--- patches sample')
for p in st['patches'][:6]:
    print(p)
cu = [p for p in st['patches'] if p.get('type') == 'shape' and p.get('item') == 'CuCuCuCu']
print('cu patches', len(cu), cu[:3])
