
import json, sys, time, urllib.request
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.router import ConveyorRouter
from planner.shape_analyzer import analyze_target_goal

URL = "http://127.0.0.1:8765/api/rpc"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=25):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=timeout + 10) as r:
        return json.loads(r.read().decode("utf-8"))
def ok(res):
    if not res.get("success"):
        raise SystemExit("RPC FAIL " + action_name + ": " + json.dumps(res)[:500])
    return res["result"]

st = ok(rpc("get_game_state"))
base = st["goal"]["delivered"]
print("baseline delivered", base, "entities", len(st["entities"]))

# 1) wipe everything except the hub, so the planner must rebuild from scratch
kill = [{"x": e["x"], "y": e["y"]} for e in st["entities"] if str(e.get("building","")).lower().find("hub") < 0]
print("delete", json.dumps(ok(rpc("delete_batch", {"coords": kill}))))
time.sleep(0.5)

st = ok(rpc("get_game_state"))
obstacles = {(e["x"], e["y"]) for e in st["entities"]}
patches = st.get("patches", [])
req = analyze_target_goal(st["goal"]["shape"])
print("req", req.op_type, req.raw_shape, req.chain)

# 2) pick the patch exactly like main.py's chain branch does
cands = [p for p in patches if p.get("type") == "shape" and p.get("item") == req.raw_shape]
cands.sort(key=lambda p: abs(p["tileX"]) + abs(p["tileY"]))
patch_pos = (int(round(cands[0]["tileX"])), int(round(cands[0]["tileY"])))
router = ConveyorRouter()
hub_slot, entry_dir = router.find_nearest_hub_slot(patch_pos, obstacles=obstacles)
specs = router.plan_chain_and_conveyor(patch_pos, hub_slot, entry_dir, obstacles, req.chain)
print("patch", patch_pos, "hub_slot", hub_slot, "entry_dir", entry_dir, "specs", len(specs) if specs else None)
if not specs:
    raise SystemExit("planner returned no specs")
payload = [json.loads(s.model_dump_json()) for s in specs]
print("preflight", json.dumps(ok(rpc("preflight_check", {"entities": payload})))[:200])
res = ok(rpc("execute_batch", {"entities": payload, "expectedRevision": st["revision"], "force": True}))
print("execute", json.dumps(res))

# 3) sample delivery for ~40s
for i in range(5):
    time.sleep(8)
    s = ok(rpc("get_game_state"))
    print("t+%ds delivered" % ((i + 1) * 8), s["goal"]["delivered"], "entities", len(s["entities"]), "rev", s["revision"])
