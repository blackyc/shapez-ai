import json, sys, urllib.request
sys.path.insert(0, "E:/shapez-AI/shapez-ai/python")
from planner.router import ConveyorRouter, manhattan_distance
from planner.shape_analyzer import analyze_target_goal
from planner.route_validator import validate_route
from main import ShapezAiOrchestrator

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=20):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 5).read()).get("result")

st = rpc("get_game_state")
req = analyze_target_goal("CpCpCpCp")
hub = st.get("hub") or {}
b = hub.get("bounds") if isinstance(hub.get("bounds"), dict) else hub
router = ConveyorRouter((int(b.get("x",-2)), int(b.get("y",-2)),
                         int(b.get("w") or b.get("width") or 4), int(b.get("h") or b.get("height") or 4)))
obstacles = router.obstacles_from_entities(st.get("entities") or [])
orch = object.__new__(ShapezAiOrchestrator)
cands = orch._mix_paint_candidates(req, st.get("patches") or [])
print("candidates:", cands)
for shape_pos, c1, c2 in cands:
    if shape_pos in obstacles:
        print("skip shape in obstacle", shape_pos); continue
    slot, d = router.find_nearest_hub_slot(c1, obstacles=obstacles)
    specs = router.plan_mix_and_paint_line(shape_pos, c1, c2, slot, d, obstacles)
    print("try", shape_pos, c1, c2, "slot", slot, "specs", None if specs is None else len(specs))
    if specs:
        rep = validate_route(specs, router.hub_tiles)
        print("  validate:", rep["ok"], rep["errors"][:3])
        break
