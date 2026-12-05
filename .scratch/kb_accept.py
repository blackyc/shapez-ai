import json, sys, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shapez-ai" / "python"))

from planner.design_selector import DesignSelector, RuntimeCompatibility
from planner.shape_analyzer import analyze_target_goal
from planner.router import ConveyorRouter

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=15):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 5).read())

state = rpc("get_game_state")["result"]
target = state["goal"]["shape"]
req = analyze_target_goal(target)
print("goal", target, "| requirement", req.op_type, req.raw_shape, getattr(req, "chain", None))

selector = DesignSelector()
compat = RuntimeCompatibility.from_game_state(state, mod_ids=[], paused=False)
res = selector.select(target, compat, requirement=req, allow_unverified=False)
print("SELECT:", res.summary())
for cand in res.candidates:
    print("  cand", cand.design_id, "buildable", cand.buildable, "score", cand.score,
          "rejected", cand.rejected[:2])

if not res.used_knowledge_base:
    raise SystemExit("no KB design selected")

cand = res.chosen
port = selector.output_port(cand)
print("PORT:", port)
router = ConveyorRouter()
hub_slot = router.find_hub_slot_for_rotation(port["rotation"], from_pos=(0, 0))
print("HUB SLOT:", hub_slot)
anchor = (hub_slot[0][0] - port["x"], hub_slot[0][1] - port["y"])
print("ANCHOR:", anchor)

anchored = selector.select(target, compat, requirement=req, anchor=anchor, allow_unverified=False)
print("ANCHORED SELECT:", anchored.summary())

built = selector.build_entities(anchored.chosen, anchor)
print("BUILT entities:", len(built["entities"]), "warnings", built["warnings"])
verify = selector.verify_placement(anchored.chosen, state["entities"], anchor)
print("VERIFY:", json.dumps({k: verify.get(k) for k in ("ok", "checked_cells", "missing", "mismatched", "extra")}, ensure_ascii=False)[:600])

live = {(e["x"], e["y"]): e for e in state["entities"] if e.get("building") != "hub"}
spec = {(e["x"], e["y"]): e for e in built["entities"]}
print("live-only:", sorted(set(live) - set(spec))[:8])
print("spec-only:", sorted(set(spec) - set(live))[:8])
diff = [t for t in set(live) & set(spec)
        if (live[t]["building"], int(live[t].get("rotation") or 0), int(live[t].get("rotationVariant") or 0))
        != (spec[t]["building"], int(spec[t].get("rotation") or 0), int(spec[t].get("rotationVariant") or 0))]
print("field mismatches:", diff[:8])
print("payload:", json.dumps(anchored.history_payload(), ensure_ascii=False)[:400])
