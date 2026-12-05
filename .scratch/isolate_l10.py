import json, sys, time, urllib.request, itertools
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.router import ConveyorRouter
from planner.shape_analyzer import analyze_target_goal
from planner.route_validator import validate_route

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def http(path, body=None, timeout=90):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request('http://127.0.0.1:8765' + path, data=data, headers={'Content-Type': 'application/json'}, method='POST' if data else 'GET')
    return json.loads(op.open(req, timeout=timeout).read())
def rpc(action, params=None, timeout=60):
    env = http('/api/rpc', {'action': action, 'params': params or {}, 'timeout': timeout})
    r = env.get('result')
    while isinstance(r, dict) and set(r.keys()) <= {'success', 'result'} and 'result' in r:
        r = r['result']
    return r

print('pause', http('/api/pause', {'paused': True}))
st = rpc('get_game_state')
coords = [{'x': int(e['x']), 'y': int(e['y'])} for e in (st.get('entities') or []) if e.get('building') not in ('hub', 'SkHubBuilding')]
print('clear', len(coords))
if coords:
    print(rpc('delete_batch', {'coords': coords, 'force': True}))

router = ConveyorRouter()
st = rpc('get_game_state')
obstacles = router.obstacles_from_entities(st.get('entities') or [])
req = analyze_target_goal('ScScScSc')
print('req', req.op_type, req.raw_shape, req.color)

def patches(item):
    out = []
    for p in st.get('patches') or []:
        it = p.get('item')
        if isinstance(it, dict):
            it = it.get('item') or it.get('color')
        if it == item:
            out.append((int(p['tileX']), int(p['tileY'])))
    return out

sp = patches(req.raw_shape)
colors = ['green', 'blue']
best = None
for a, b in itertools.combinations([p for c in colors for p in patches(c)], 2):
    d = abs(a[0] - b[0]) + abs(a[1] - b[1])
    if best is None or d < best[0]:
        best = (d, a, b)
print('shape patches', sp[:3], 'color pair dist', best[0], best[1], best[2])
c1, c2 = best[1], best[2]
hub_slot, entry_dir = router.find_nearest_hub_slot((0, 0))
print('hub_slot', hub_slot, entry_dir)
specs = router.plan_mix_and_paint_line(sp[0], c1, c2, hub_slot, entry_dir, obstacles)
print('specs', None if specs is None else len(specs))
if not specs:
    raise SystemExit('planning failed')
rep = validate_route(specs, router.hub_tiles)
print('validate', rep['ok'], rep['errors'][:4])
payload = [s.model_dump() for s in specs]
print('preflight', rpc('preflight_check', {'entities': payload}))
print('exec', rpc('execute_batch', {'entities': payload, 'force': True}))
for i in range(7):
    time.sleep(12)
    g = (rpc('get_game_state').get('goal') or {})
    print(f"t+{(i+1)*12}s delivered {g.get('delivered')}/{g.get('required')}")
