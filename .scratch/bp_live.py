import json, sys, urllib.request
sys.path.insert(0, "E:/shapez-AI/shapez-ai/python")
from planner.blueprints import Blueprint, compare_blueprint
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=25):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+8).read()).get("result")
st = rpc("get_game_state")
ents = st.get("entities") or []
bp = Blueprint.capture_around("level8_cut_paint", ents, (0, 0), radius=40)
print("captured", len(bp.entities), "entities, origin", bp.origin)
report = compare_blueprint(bp, ents, anchor=bp.origin)
print("compare ok:", report["ok"], "checked", report["checked"], "missing", len(report["missing"]), "mismatched", len(report["mismatched"]))
specs = bp.to_specs((300, 300))
print("paste specs:", len(specs), "first:", specs[0].building, specs[0].x, specs[0].y)
rot = bp.transformed(rotate=180)
print("rotate180 first:", rot.entities[0]["x"], rot.entities[0]["y"], rot.entities[0].get("rotation"))
print("tiles:", len(bp.tiles((300, 300))))
