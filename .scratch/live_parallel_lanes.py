import json, sys, time, urllib.request
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.router import ConveyorRouter, patch_tiles
from planner.route_validator import validate_route

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=90):
    body = json.dumps({'action': action, 'params': params or {}, 'timeout': timeout}).encode()
    req = urllib.request.Request('http://127.0.0.1:8765/api/rpc', body, {'Content-Type': 'application/json'})
    r = json.loads(op.open(req, timeout=timeout + 10).read()).get('result')
    while isinstance(r, dict) and set(r.keys()) <= {'success', 'result'} and 'result' in r:
        r = r['result']
    return r

router = ConveyorRouter()
def state():
    return rpc('get_game_state')

st = state()
print('level', st['level'], 'goal', st['goal']['shape'], st['goal']['delivered'], '/', st['goal']['required'])
d0 = int(st['goal']['delivered'])
time.sleep(40)
st = state()
d1 = int(st['goal']['delivered'])
print(f'baseline: {d0} -> {d1} = {(d1 - d0) * 1.5:.0f}/min')

obs = router.obstacles_from_entities(st['entities'])
patches = st['patches']
def free(tile):
    return tile not in obs

greens = [p for p in patches if p.get('type') == 'color' and p.get('item') == 'green']
blues = [p for p in patches if p.get('type') == 'color' and p.get('item') == 'blue']
sus = [p for p in patches if p.get('type') == 'shape' and p.get('item') == 'SuSuSuSu']
pairs = []
for g in greens:
    for b in blues:
        gp = (int(g['tileX']), int(g['tileY']))
        bp = (int(b['tileX']), int(b['tileY']))
        if gp in obs or bp in obs:
            continue
        dist = abs(gp[0] - bp[0]) + abs(gp[1] - bp[1])
        pairs.append((dist, gp, bp))
pairs.sort()
print('free green/blue pairs', len(pairs), pairs[:3])

plan = None
for dist, gp, bp in pairs[:6]:
    mid = ((gp[0] + bp[0]) / 2, (gp[1] + bp[1]) / 2)
    shape_tiles = []
    for s in sus:
        for t in patch_tiles(s):
            if t not in obs:
                shape_tiles.append(t)
    shape_tiles.sort(key=lambda t: abs(t[0] - mid[0]) + abs(t[1] - mid[1]))
    if not shape_tiles:
        continue
    plan = router.plan_parallel_lines(
        lambda st_t, hs, ed, ob: router.plan_mix_and_paint_line(st_t, gp, bp, hs, ed, ob),
        shape_tiles[:6], obstacles=obs, max_lanes=2,
    )
    if plan:
        print('dye pair', gp, bp, 'dist', dist)
        break

if not plan:
    print('no parallel mix lane could be planned')
    raise SystemExit(0)

specs, lanes = plan
print('lanes', lanes)
print('specs', len(specs))
report = validate_route(specs, router.hub_tiles)
print('validate', report['ok'], report['errors'][:3])
payload = [s.model_dump() for s in specs]
print('preflight', rpc('preflight_check', {'entities': payload}))
ex = rpc('execute_batch', {'entities': payload, 'force': True})
print('exec', {k: ex.get(k) for k in ('success', 'placedCount', 'detail', 'error')})

marks = []
for i in range(6):
    time.sleep(30)
    st = state()
    marks.append((int(st['goal']['delivered']), st['goal'].get('required')))
    print('t+%ds delivered %s' % ((i + 1) * 30, marks[-1][0]))
print('after: rate %.0f/min' % ((marks[-1][0] - d1) / 3.0))
json.dump({'coords': [{'x': s.x, 'y': s.y} for s in specs]}, open(r'E:\shapez-AI\.scratch\last_parallel_rig.json', 'w'))