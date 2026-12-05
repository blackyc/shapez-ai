
import json, sys, urllib.request, collections
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.router import ConveyorRouter, get_cutter_geometry, ROTATION_TO_DIR, OFFSETS, manhattan_distance
from planner.shape_analyzer import analyze_target_goal

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def rpc(action, params=None, timeout=15):
    data = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=data,
                                 headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=timeout + 10) as r:
        return json.loads(r.read().decode())

st = rpc("get_game_state", timeout=25)
if not st.get("success"):
    print("RPC FAIL", st); sys.exit(1)
s = st["result"]
goal = s.get("goal", {})
target = goal.get("shape")
req = analyze_target_goal(target)
print("level", s.get("level"), "goal", goal, "rev", s.get("revision"), "fps", s.get("fps"))
print("entities", len(s.get("entities", [])), "patches", len(s.get("patches", [])))
print("req", req)

obstacles = {(e["x"], e["y"]) for e in s.get("entities", [])}
patches = s.get("patches", [])
matching = [p for p in patches if p.get("type") == "shape" and p.get("item") == req.raw_shape]
print("CuCuCuCu patches:", [(p["tileX"], p["tileY"]) for p in matching])
matching.sort(key=lambda p: abs(p["tileX"]) + abs(p["tileY"]))
chosen = matching[0]
patch_pos = (int(round(chosen["tileX"])), int(round(chosen["tileY"])))
print("chosen patch", patch_pos, "blocked?", patch_pos in obstacles)

r = ConveyorRouter()
hub_slot, entry_dir = r.find_nearest_hub_slot(patch_pos, obstacles=obstacles)
print("hub_slot", hub_slot, "entry_dir", entry_dir)

specs = r.plan_cutter_and_conveyor(patch_pos, hub_slot, entry_dir, obstacles,
                                   keep_half=req.keep_half or 0, rotation=req.rotation)
print("RESULT specs:", None if not specs else len(specs))
if specs:
    for e in specs:
        d = e.model_dump() if hasattr(e, "model_dump") else e
        print("  ", d.get("building"), d.get("x"), d.get("y"), d.get("rotation"), d.get("variant"))

# diagnostics: replicate the scan to see rejection reasons
miner_x, miner_y = patch_pos
best_delta = None; min_dist = 1e9
for delta in OFFSETS:
    nb = (miner_x + delta[0], miner_y + delta[1])
    if not r.is_blocked(nb, obstacles):
        d = manhattan_distance(nb, hub_slot)
        if d < min_dist:
            min_dist, best_delta = d, delta
print("miner best_delta", best_delta, "miner_rot", OFFSETS.get(best_delta))
if best_delta:
    belt_start = (miner_x + best_delta[0], miner_y + best_delta[1])
base_obs = obstacles | {(miner_x, miner_y)}
rot_variant = {90: "default", 180: "rotate180", 270: "ccw"}.get(req.rotation)
reasons = collections.Counter()
placements = []
for dy in range(-8, 9):
    for dx in range(-8, 9):
        cx, cy = miner_x + dx, miner_y + dy
        for c_rot in (0, 90, 180, 270):
            footprint, t_input, in_dir, t_trash, t_raw_out, out_dir = get_cutter_geometry(cx, cy, c_rot, req.keep_half or 0)
            needed = footprint | {t_input, t_trash, t_raw_out}
            if rot_variant:
                dxo, dyo = ROTATION_TO_DIR[out_dir]
                t_rot = t_raw_out
                t_out = (t_rot[0] + dxo, t_rot[1] + dyo)
                needed |= {t_rot, t_out}
            else:
                t_rot = None; t_out = t_raw_out
            if any(r.is_blocked(t, base_obs) for t in needed):
                reasons["blocked_tiles"] += 1
                continue
            placements.append((cx, cy, c_rot))
            occ = footprint | {t_trash}
            if t_rot: occ.add(t_rot)
            obs1 = base_obs | occ | {t_out}
            p1 = r.find_path(belt_start, t_input, obs1, max_search=1200)
            if not p1:
                reasons["path1_fail"] += 1
                continue
            obs2 = base_obs | set(p1) | occ
            p2 = r.find_path(t_out, hub_slot, obs2, max_search=2500)
            if not p2:
                reasons["path2_fail"] += 1
                continue
            reasons["ok"] += 1
print("free placements:", len(placements), "reasons:", dict(reasons))
near = sorted({(p[0]-miner_x, p[1]-miner_y) for p in placements})[:20]
print("first placements rel:", near)
