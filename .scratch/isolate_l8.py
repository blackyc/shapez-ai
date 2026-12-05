import json, sys, time, urllib.request
sys.path.insert(0,'shapez-ai/python')
from planner.router import ConveyorRouter, footprint_tiles, ROTATION_TO_DIR
from planner.shape_analyzer import analyze_target_goal

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def http(path, body=None, timeout=90):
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
if coords:
    print('clear', rpc('delete_batch', {'coords': coords, 'force': True}))

router = ConveyorRouter()
state = rpc('get_game_state')
obstacles = router.obstacles_from_entities(state.get('entities') or [])
req = analyze_target_goal('RbRb----')
print('req', req.op_type, req.raw_shape, req.keep_half, req.rotation, req.color)

def patches(item):
    out = []
    for p in state.get('patches') or []:
        it = p.get('item')
        if isinstance(it, dict): it = it.get('item') or it.get('color')
        if it == item: out.append((int(p['tileX']), int(p['tileY'])))
    return sorted(out, key=lambda t: abs(t[0])+abs(t[1]))
sp, cp = patches(req.raw_shape), patches(req.color)
print('patches', req.raw_shape, sp[:3], req.color, cp[:3])
hub_slot, entry_dir = router.find_nearest_hub_slot((0,0))
print('hub_slot', hub_slot, 'entry_dir', entry_dir)
specs = router.plan_cut_and_paint_line(sp[0], cp[0], hub_slot, entry_dir, obstacles, keep_half=req.keep_half, rotation=req.rotation)
print('specs', len(specs) if specs else None)
if specs:
    payload = [s.model_dump() for s in specs]
    pf = rpc('preflight_check', {'entities': payload})
    print('preflight', pf)
    if pf.get('valid'):
        print('exec', rpc('execute_batch', {'entities': payload, 'force': True}))
        time.sleep(2)
        for i in range(5):
            g = (rpc('get_game_state').get('goal') or {})
            print(f"  t+{i*10}s delivered {g.get('delivered')}/{g.get('required')}")
            time.sleep(10)
