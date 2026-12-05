import json, sys, time, urllib.request
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from bridge.protocol import EntitySpec

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=60):
    body = json.dumps({'action': action, 'params': params or {}, 'timeout': timeout}).encode()
    req = urllib.request.Request('http://127.0.0.1:8765/api/rpc', body, {'Content-Type': 'application/json'})
    r = json.loads(op.open(req, timeout=timeout+10).read()).get('result')
    while isinstance(r, dict) and set(r.keys()) <= {'success','result'} and 'result' in r:
        r = r['result']
    return r

def spec(b, x, y, rot=0, var=None, rv=0):
    return EntitySpec(building=b, x=x, y=y, rotation=rot, rotationVariant=rv, variant=var or 'default')

# restore the level-10 SuSuSuSu miner that a careless cleanup removed
restore = [spec('miner', 83, -24, 180)]
print('restore preflight', rpc('preflight_check', {'entities': [s.model_dump() for s in restore]}))
print('restore', rpc('execute_batch', {'entities': [s.model_dump() for s in restore], 'force': True}))

px, py = 102, 51
rig = [
    spec('miner', px, py, 0), spec('belt', px, py-1, 0),
    spec('balancer', px, py-2, 0, 'splitter'),
    spec('belt', px, py-3, 0), spec('trash', px, py-4),
    spec('belt', px+1, py-2, 90), spec('belt', px+2, py-2, 90), spec('trash', px+3, py-2),
]
payload = [s.model_dump() for s in rig]
print('preflight', rpc('preflight_check', {'entities': payload}))
print('exec', rpc('execute_batch', {'entities': payload, 'force': True}))
time.sleep(22)
pts = [[px, py-1], [px, py-2], [px, py-3], [px+1, py-2], [px+2, py-2]]
code = '''
const pts = __PTS__;
const out = [];
for (const p of pts) {
  const e = root.map.getTileContent({x: p[0], y: p[1]}, "regular");
  if (!e) { out.push({at: p.join(","), empty: true}); continue; }
  const b = e.components.Belt;
  const rec = {at: p.join(","), rot: e.rotation, rv: e.rotationVariant};
  if (b && b.assignedPath) { rec.items = (b.assignedPath.items||[]).length; rec.spacing = +b.assignedPath.spacingToFirstItem.toFixed(2); }
  out.push(rec);
}
return out;
'''.replace('__PTS__', json.dumps(pts))
res = rpc('eval_code', {'code': code})
data = res.get('result') if isinstance(res, dict) else res
if isinstance(data, dict): data = data.get('result') or []
for r in data: print(json.dumps(r, ensure_ascii=False))
print('cleanup', rpc('delete_batch', {'coords': [{'x': s.x, 'y': s.y} for s in rig], 'force': True}))
