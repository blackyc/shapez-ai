import json, urllib.request, sys
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.route_validator import validate_route, outbound_tile
from planner.router import ConveyorRouter, footprint_tiles
from bridge.protocol import EntitySpec

op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=40):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")

st = rpc("get_game_state")
st = st.get("result", st)
ents = st["entities"]
specs = []
for e in ents:
    specs.append(EntitySpec(building=e["building"], x=e["x"], y=e["y"],
        rotation=e.get("rotation", 0), rotationVariant=e.get("rotationVariant", 0),
        variant=e.get("variant") or "default", layer=e.get("layer") or "regular"))
router = ConveyorRouter()
rep = validate_route(specs, router.hub_tiles)
print("ok", rep["ok"], "errors", len(rep["errors"]), "warnings", len(rep["warnings"]))
for x in rep["errors"][:12]:
    print(" E", x)
for x in rep["warnings"][:8]:
    print(" W", x)
