import json, sys, urllib.request
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.router import ConveyorRouter, footprint_tiles
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=60):
    body = json.dumps({'action': action, 'params': params or {}, 'timeout': timeout}).encode()
    req = urllib.request.Request('http://127.0.0.1:8765/api/rpc', body, {'Content-Type': 'application/json'})
    r = json.loads(op.open(req, timeout=timeout+10).read()).get('result')
    while isinstance(r, dict) and set(r.keys()) <= {'success','result'} and 'result' in r:
        r = r['result']
    return r

st = rpc('get_game_state')
router = ConveyorRouter()
obs = router.obstacles_from_entities(st['entities'])
cands = []
for p in st['patches']:
    if p.get('type') != 'shape' or p.get('item') != 'CuCuCuCu':
        continue
    x, y = int(p['tileX']), int(p['tileY'])
    tiles = [(x + dx, y + dy) for dx in range(2) for dy in range(2)]
    if any(t in obs for t in tiles):
        continue
    cands.append(([(t in obs) for t in tiles], p))
print('clean 2x2 Cu patches', len(cands), cands[:3])
target = cands[0][1]
x, y = int(target['tileX']), int(target['tileY'])
placed = []
for (mx, my) in [(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)]:
    res = rpc('preflight_check', {'entities': [{'building': 'miner', 'x': mx, 'y': my, 'rotation': 0}]})
    ex = rpc('execute_batch', {'entities': [{'building': 'miner', 'x': mx, 'y': my, 'rotation': 0}], 'force': True})
    print(mx, my, 'preflight', res, 'exec', {k: ex.get(k) for k in ('success', 'placedCount', 'detail', 'error')})
    if ex.get('success') and ex.get('placedCount'):
        placed.append({'x': mx, 'y': my})
print('placed', placed)
r = rpc('eval_code', {'code': '''
const out = [];
for (const [x, y] of %s) {
  const e = root.map.getTileContent({x: x, y: y}, "regular");
  const m = e && e.components.ItemProcessor;
  out.push({at: x + "," + y, type: e ? e.type : null, progress: m && m.slot ? m.slot.progress : null});
}
return out;
''' % json.dumps([[p['x'], p['y']] for p in placed])})
print('after 6s:')
import time
time.sleep(6)
r = rpc('eval_code', {'code': '''
const out = [];
for (const [x, y] of %s) {
  const e = root.map.getTileContent({x: x, y: y}, "regular");
  const m = e && e.components.ItemProcessor;
  out.push({at: x + "," + y, type: e ? e.type : null, progress: m && m.slot ? +m.slot.progress.toFixed(2) : null});
}
return out;
''' % json.dumps([[p['x'], p['y']] for p in placed])})
print(json.dumps(r, ensure_ascii=False))
print('cleanup', rpc('delete_batch', {'coords': placed, 'force': True}))
