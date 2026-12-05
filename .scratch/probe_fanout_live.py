import json, sys, time, urllib.request
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from bridge.protocol import EntitySpec
from planner.router import plan_fanout
from planner.route_validator import validate_route
from planner.router import ConveyorRouter

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=60):
    body = json.dumps({'action': action, 'params': params or {}, 'timeout': timeout}).encode()
    req = urllib.request.Request('http://127.0.0.1:8765/api/rpc', body, {'Content-Type': 'application/json'})
    r = json.loads(op.open(req, timeout=timeout+10).read()).get('result')
    while isinstance(r, dict) and set(r.keys()) <= {'success','result'} and 'result' in r:
        r = r['result']
    return r

def belt(x, y, rot):
    return EntitySpec(building='belt', x=x, y=y, rotation=rot)

px, py = 102, 51
specs = [EntitySpec(building='miner', x=px, y=py, rotation=0), belt(px, py-1, 0)]
fan, branches = plan_fanout((px, py-1), 0, 3)
specs.extend(fan)
dirs = {0: (0,-1), 90: (1,0), 180: (0,1), 270: (-1,0)}
lanes = []
for tile, rot in branches:
    specs.append(belt(tile[0], tile[1], rot))
    d = dirs[rot]
    specs.append(EntitySpec(building='trash', x=tile[0]+d[0], y=tile[1]+d[1], rotation=0))
    lanes.append(tile)
rep = validate_route(specs, ConveyorRouter().hub_tiles)
print('validate', rep['ok'], rep['errors'][:3])
payload = [s.model_dump() for s in specs]
print('preflight', rpc('preflight_check', {'entities': payload}))
print('exec', rpc('execute_batch', {'entities': payload, 'force': True}))

time.sleep(20)
pts = [[s.x, s.y] for s in specs]
code = '''
const pts = __PTS__;
const out = [];
for (const p of pts) {
  const e = root.map.getTileContent({x: p[0], y: p[1]}, "regular");
  if (!e) continue;
  const b = e.components.Belt;
  if (!b || !b.assignedPath) continue;
  out.push({at: p.join(","), items: (b.assignedPath.items||[]).length, spacing: +b.assignedPath.spacingToFirstItem.toFixed(2)});
}
return out;
'''.replace('__PTS__', json.dumps(pts))
res = rpc('eval_code', {'code': code})
data = res.get('result') if isinstance(res, dict) else res
if isinstance(data, dict): data = data.get('result') or []
print('lanes', lanes)
for r in data: print(json.dumps(r, ensure_ascii=False))
print('cleanup', rpc('delete_batch', {'coords': [{'x': s.x, 'y': s.y} for s in specs], 'force': True}))
