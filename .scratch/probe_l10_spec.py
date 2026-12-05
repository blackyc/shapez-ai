import json, urllib.request, sys
sys.path.insert(0, r"E:\shapez-AI\shapez-ai\python")
from planner.route_validator import outbound_tile
from bridge.protocol import EntitySpec
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def get(path):
    return json.loads(op.open("http://127.0.0.1:8765" + path, timeout=20).read())
s = get("/api/session")
line = s["active_lines"]["line_lvl_10_ScScScSc"]
specs = line["specs"]
print("specs", len(specs), "hub_slot", s.get("short_term_plan"))
from collections import Counter
print(Counter(x["building"] for x in specs))
belts = {(x["x"], x["y"]): x for x in specs if x["building"] == "belt"}
tiles = {(x["x"], x["y"]) for x in specs}
for x in specs:
    if x["building"] != "belt":
        print(x["building"], x["x"], x["y"], "rot", x["rotation"], "var", x.get("variant"), "rv", x.get("rotationVariant"))
bad = []
for t, x in belts.items():
    d = outbound_tile(EntitySpec(**{k: x.get(k) for k in ("building","x","y","rotation","rotationVariant","variant","layer") if x.get(k) is not None}))
    if d not in belts and d not in tiles:
        bad.append((t, d, x.get("rotation"), x.get("rotationVariant")))
print("plan belts whose target is not in plan:", len(bad), bad[:6])
