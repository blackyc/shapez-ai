import copy, json, sys, urllib.request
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
print("LIVE goal", target, "| chain", getattr(req, "chain", None), "| delivered", state["goal"]["delivered"], "/", state["goal"]["required"])

selector = DesignSelector()
router = ConveyorRouter()

# --- A. fresh map: only the hub exists, ore intact -------------------------
fresh = copy.deepcopy(state)
fresh["entities"] = [e for e in state["entities"] if e.get("building") == "hub"]
compat_fresh = RuntimeCompatibility.from_game_state(fresh, mod_ids=[], paused=False)
print("hub box parsed:", compat_fresh.hub, "| ore items:", len(compat_fresh.patches))

port = None
res = selector.select(target, compat_fresh, requirement=req, allow_unverified=False)
print("A SELECT:", res.summary())
if res.used_knowledge_base:
    cand = res.chosen
    port = selector.output_port(cand)
    placed_anchor = None
    for slot in sorted((s for s in router.hub_entry_slots() if s[1] == port["rotation"]),
                       key=lambda s: abs(s[0][0]) + abs(s[0][1])):
        anchor = (slot[0][0] - port["x"], slot[0][1] - port["y"])
        trial = selector.select(target, compat_fresh, requirement=req, anchor=anchor, allow_unverified=False)
        if trial.used_knowledge_base:
            placed_anchor = anchor
            print("A ANCHOR:", anchor, "via slot", slot)
            built = selector.build_entities(trial.chosen, anchor)
            print("A entities:", len(built["entities"]), "warnings", built["warnings"])
            print("A miner tile:", [(e["x"], e["y"]) for e in built["entities"] if e["building"] == "miner"])
            print("A payload:", json.dumps(trial.history_payload(), ensure_ascii=False)[:300])
            break
        print("A slot rejected:", slot, trial.fallback_reason[:120])

# --- B. live map: the design is already deployed, so anchoring must reject --
compat_live = RuntimeCompatibility.from_game_state(state, mod_ids=[], paused=False)
res_live = selector.select(target, compat_live, requirement=req, allow_unverified=False)
print("B SELECT (no anchor):", res_live.summary())

# --- C. verify the live factory against the stored layout -------------------
if res_live.used_knowledge_base:
    cand = res_live.chosen
    port = selector.output_port(cand)
    feeders = [e for e in state["entities"] if e.get("building") != "hub" and e.get("building") == "belt"]
    live_anchor = None
    for e in feeders:
        out = None
        rot = int(e.get("rotation") or 0)
        rv = int(e.get("rotationVariant") or 0)
        rot = (rot - 90) % 360 if rv == 1 else (rot + 90) % 360 if rv == 2 else rot
        vec = {0: (0, -1), 90: (1, 0), 180: (0, 1), 270: (-1, 0)}[rot % 360]
        tgt = (e["x"] + vec[0], e["y"] + vec[1])
        hub = compat_live.hub
        if hub and hub[0] <= tgt[0] < hub[0] + hub[2] and hub[1] <= tgt[1] < hub[1] + hub[3]:
            live_anchor = (e["x"] - port["x"], e["y"] - port["y"])
            break
    print("C live anchor:", live_anchor)
    verify = selector.verify_placement(cand, state["entities"], live_anchor)
    print("C VERIFY:", json.dumps({k: verify.get(k) for k in ("ok", "checked_cells", "missing", "mismatched", "extra", "warnings")}, ensure_ascii=False)[:700])
