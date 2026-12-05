import json, sys, urllib.request
sys.path.insert(0, "E:/shapez-AI/shapez-ai/python")
from planner.router import ConveyorRouter, manhattan_distance, OFFSETS
from planner.shape_analyzer import analyze_target_goal

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=20):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 5).read()).get("result")
st = rpc("get_game_state")
hub = st.get("hub") or {}
b = hub.get("bounds") if isinstance(hub.get("bounds"), dict) else hub
router = ConveyorRouter((int(b.get("x",-2)), int(b.get("y",-2)),
                         int(b.get("w") or b.get("width") or 4), int(b.get("h") or b.get("height") or 4)))
obstacles = router.obstacles_from_entities(st.get("entities") or [])
shape = (71, -24); c1 = (89, 22); c2 = (89, 7)
hub_entry = (1, 2)
def best_start(pt):
    best = None; bd = 1e9
    for d, rot in OFFSETS.items():
        n = (pt[0]+d[0], pt[1]+d[1])
        if not router.is_blocked(n, obstacles):
            dist = manhattan_distance(n, hub_entry)
            if dist < bd: bd, best = dist, (n, d, rot)
    return best
sbs = best_start(shape); c1bs = best_start(c1); c2bs = best_start(c2)
print("starts:", sbs, c1bs, c2bs)
base_obs = obstacles | {shape, c1, c2}
cnt = {"blocked":0, "out":0, "shape":0, "c1":0, "c2":0, "ok":0}
for py in range(hub_entry[1]-8, hub_entry[1]+9):
    for px in range(hub_entry[0]-8, hub_entry[0]+9):
        t = {(px,py),(px+1,py),(px,py-2),(px+1,py-2),(px+1,py-1),(px+1,py-3),(px,py-3),(px-1,py),(px+2,py)}
        if any(router.is_blocked(x, base_obs) for x in t):
            cnt["blocked"] += 1; continue
        obs = base_obs | t; obs.discard((px+2,py))
        if not router.find_path((px+2,py), hub_entry, obs, max_search=3000):
            cnt["out"] += 1; continue
        po = router.find_path((px+2,py), hub_entry, obs, max_search=3000)
        obs2 = base_obs | t | set(po); obs2.discard((px-1,py))
        if not router.find_path(sbs[0], (px-1,py), obs2, max_search=4000):
            cnt["shape"] += 1; continue
        ps = router.find_path(sbs[0], (px-1,py), obs2, max_search=4000)
        obs3 = base_obs | t | set(po) | set(ps); obs3.discard((px+1,py-3))
        if not router.find_path(c1bs[0], (px+1,py-3), obs3, max_search=4000):
            cnt["c1"] += 1; continue
        pc1 = router.find_path(c1bs[0], (px+1,py-3), obs3, max_search=4000)
        obs4 = base_obs | t | set(po) | set(ps) | set(pc1); obs4.discard((px,py-3))
        if not router.find_path(c2bs[0], (px,py-3), obs4, max_search=5000):
            cnt["c2"] += 1; continue
        cnt["ok"] += 1
        print("OK at", px, py)
print(cnt)
