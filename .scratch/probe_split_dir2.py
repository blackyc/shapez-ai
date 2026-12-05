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

px, py = 102, 51
rig = [
    spec('miner', px, py, 0), spec('belt', px, py-1, 0),
    spec('balancer', px, py-2, 0, 'splitter'),
    spec('belt', px, py-3, 0), spec('trash', px, py-4),
    spec('belt', px+1, py-2, 90), spec('belt', px+2, py-2, 90), spec('trash', px+3, py-2),
]
print('exec', rpc('execute_batch', {'entities': [s.model_dump() for s in rig], 'force': True}))
time.sleep(10)
pts = [[px, py-1], [px, py-2], [px, py-3], [px+1, py-2], [px+2, py-2], [px, py]]
code = '''
const pts = __PTS__;
const out = [];
const seen = new Set();
for (const p of pts) {
  const e = root.map.getTileContent({x: p[0], y: p[1]}, "regular");
  if (!e) { out.push({at: p.join(","), empty: true}); continue; }
  if (seen.has(e.uid)) continue; seen.add(e.uid);
  const sme = e.components.StaticMapEntity;
  const rec = {at: p.join(","), type: e.type, rot: e.rotation, rv: e.rotationVariant,
               origin: sme ? [sme.origin.x, sme.origin.y] : null};
  const ej = e.components.ItemEjector;
  if (ej) rec.eject = ej.slots.map(s => {
    const w = sme.localTileToWorld(s.pos), d = sme.localDirectionToWorld(s.direction);
    const v = {top:[0,-1], right:[1,0], bottom:[0,1], left:[-1,0]}[d] || [0,0];
    return {from:[w.x,w.y], dir:d, to:[w.x+v[0], w.y+v[1]], item: s.item ? (s.item.getAsCopyableKey? s.item.getAsCopyableKey() : "?") : null};
  });
  const ac = e.components.ItemAcceptor;
  if (ac) rec.accept = ac.slots.map(s => {
    const w = sme.localTileToWorld(s.pos), d = sme.localDirectionToWorld(s.direction);
    const v = {top:[0,-1], right:[1,0], bottom:[0,1], left:[-1,0]}[d] || [0,0];
    return {tile:[w.x,w.y], dir:d, from:[w.x+v[0], w.y+v[1]]};
  });
  const b = e.components.Belt;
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
