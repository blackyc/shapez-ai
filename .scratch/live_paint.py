# -*- coding: utf-8 -*-
import json, sys, time, urllib.request
sys.path.insert(0, "shapez-ai/python")
from planner.shape_analyzer import analyze_target_goal
from planner.router import ConveyorRouter

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=25):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type":"application/json"})
    env = json.loads(op.open(req, timeout=timeout+10).read())
    r = env.get("result")
    while isinstance(r, dict) and "result" in r and set(r.keys()) <= {"success","result"}:
        r = r["result"]
    return r

st = rpc("get_game_state")
print("level", st["level"], "goal", st["goal"], "entities", len(st["entities"]), "rev", st["revision"])

# 1) cleanup previous factory (keep hub)
coords = [{"x": e["x"], "y": e["y"]} for e in st["entities"] if e.get("building") != "hub"]
if coords:
    print("delete", len(coords), rpc("delete_batch", {"coords": coords}))
time.sleep(1.0)

st = rpc("get_game_state")
print("after cleanup entities", len(st["entities"]), "rev", st["revision"])
target = st["goal"]["shape"]
req = analyze_target_goal(target)
print("req", req.op_type, req.raw_shape, req.color)

patches = st["patches"]
obstacles = {(e["x"], e["y"]) for e in st["entities"]}
router = ConveyorRouter()

shape_patches = [p for p in patches if p.get("type") == "shape" and p.get("item") == req.raw_shape] or [p for p in patches if p.get("type") == "shape"]
shape_patches.sort(key=lambda p: abs(p["tileX"]) + abs(p["tileY"]))
chosen_shape = shape_patches[0]
shape_pos = (int(chosen_shape["tileX"]), int(chosen_shape["tileY"]))

color_patches = [p for p in patches if p.get("type") == "color" and p.get("item") == req.color] or [p for p in patches if p.get("type") == "color"]
color_patches.sort(key=lambda p: abs(p["tileX"]) + abs(p["tileY"]))
chosen_color = color_patches[0]
color_pos = (int(chosen_color["tileX"]), int(chosen_color["tileY"]))
print("shape_pos", shape_pos, chosen_shape.get("item"), "color_pos", color_pos, chosen_color.get("item"))

hub_slot, entry_dir = router.find_nearest_hub_slot(color_pos, obstacles=obstacles)
print("hub_slot", hub_slot, "entry_dir", entry_dir)

specs = router.plan_painting_line(shape_pos, color_pos, hub_slot, entry_dir, obstacles)
if not specs:
    print("PLANNING FAILED")
    sys.exit(1)
print("specs", len(specs))
from collections import Counter
print(Counter(s.building for s in specs))
ents = [s.model_dump() if hasattr(s, "model_dump") else s.dict() for s in specs]
print("first", ents[:2])
print("painter:", [e for e in ents if e["building"] == "painter"])
pf = rpc("preflight_check", {"entities": ents})
print("preflight", pf)
if not pf.get("valid"):
    sys.exit(1)
res = rpc("execute_batch", {"entities": ents}, timeout=40)
print("execute", res)
for i in range(6):
    time.sleep(8)
    s2 = rpc("get_game_state")
    print("sample", i, "delivered", s2["goal"]["delivered"], "/", s2["goal"]["required"], "fps", s2.get("fps"), "entities", len(s2["entities"]))
