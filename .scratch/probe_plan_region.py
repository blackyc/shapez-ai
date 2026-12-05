import json, urllib.request, sys
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.route_validator import outbound_tile
from bridge.protocol import EntitySpec
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
s = json.loads(op.open("http://127.0.0.1:8765/api/session", timeout=20).read())
specs = s["active_lines"]["line_lvl_10_ScScScSc"]["specs"]
rows = [x for x in specs if 3 <= x["x"] <= 10 and -14 <= x["y"] <= -7]
for x in sorted(rows, key=lambda r: (r["y"], r["x"])):
    spec = EntitySpec(**{k: x.get(k) for k in ("building","x","y","rotation","rotationVariant","variant","layer") if x.get(k) is not None})
    to = outbound_tile(spec) if x["building"] == "belt" else None
    print(x["building"], (x["x"], x["y"]), "rot", x["rotation"], "rv", x.get("rotationVariant"), "->", to)
