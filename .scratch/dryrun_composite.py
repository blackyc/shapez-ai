import json, sys, urllib.request
sys.path.insert(0,'shapez-ai/python')
from planner.router import ConveyorRouter, footprint_tiles
from planner.shape_analyzer import analyze_target_goal

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=40):
    req = urllib.request.Request('http://127.0.0.1:8765/api/rpc',
        data=json.dumps({'action':action,'params':params or {},'timeout':timeout}).encode(),
        headers={'Content-Type':'application/json'})
    env = json.loads(op.open(req, timeout=timeout+10).read())
    r = env.get('result')
    while isinstance(r, dict) and set(r.keys()) <= {'success','result'} and 'result' in r:
        r = r['result']
    return r

state = rpc('get_game_state')
router = ConveyorRouter()
obstacles = router.obstacles_from_entities(state.get('entities') or [])

def patches(item):
    out = []
    for p in state.get('patches') or []:
        it = p.get('item')
        if isinstance(it, dict):
            it = it.get('item') or it.get('color')
        if it == item:
            out.append((int(p['tileX']), int(p['tileY'])))
    return sorted(out, key=lambda t: abs(t[0]) + abs(t[1]))

def free_near(pos, taken):
    x, y = pos
    for r in range(0, 8):
        for dx in range(-r, r+1):
            for dy in range(-r, r+1):
                cand = (x+dx, y+dy)
                if cand not in taken and cand not in obstacles:
                    return cand
    return None

hub_slot, entry_dir = router.find_nearest_hub_slot((0, 0))

for goal in ('RbRb----', 'CpCpCpCp'):
    req = analyze_target_goal(goal)
    taken = set(obstacles)
    if req.op_type == 'cut_and_paint':
        sp = patches(req.raw_shape)
        cp = patches(req.color)
        if not sp or not cp:
            print(goal, 'missing patches', req.raw_shape, len(sp), req.color, len(cp)); continue
        shape_pos = free_near(sp[0], taken); color_pos = free_near(cp[0], taken)
        specs = router.plan_cut_and_paint_line(shape_pos, color_pos, hub_slot, entry_dir, obstacles,
                                              keep_half=req.keep_half, rotation=req.rotation)
    else:
        sp = patches(req.raw_shape); c1 = patches(req.color_mix[0]); c2 = patches(req.color_mix[1])
        if not sp or not c1 or not c2:
            print(goal, 'missing patches', len(sp), len(c1), len(c2)); continue
        shape_pos = free_near(sp[0], taken)
        c1p = free_near(c1[0], taken); c2p = free_near(c2[0], taken)
        specs = router.plan_mix_and_paint_line(shape_pos, c1p, c2p, hub_slot, entry_dir, obstacles)
    if not specs:
        print(goal, '-> planner returned None'); continue
    tiles = {}
    dup = []
    for s in specs:
        for t in footprint_tiles(s.building, s.x, s.y, s.rotation, s.variant):
            if t in tiles: dup.append((t, tiles[t], s.building))
            tiles[t] = s.building
    payload = [s.model_dump() if hasattr(s,'model_dump') else s.__dict__ for s in specs]
    pf = rpc('preflight_check', {'entities': payload})
    print(goal, req.op_type, 'specs', len(specs), 'dup_tiles', len(dup), dup[:4], 'overlap_obstacles', sorted(set(tiles) & obstacles)[:5], 'preflight', pf)
