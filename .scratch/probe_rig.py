
import json, sys, urllib.request
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=15):
    data = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=data, headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=timeout + 10) as r:
        return json.loads(r.read().decode())
st = rpc("get_game_state", timeout=25)
s = st["result"]
patches = s.get("patches", [])
obs = {(e["x"], e["y"]) for e in s.get("entities", [])}
for p in patches:
    if p.get("item") in ("RuRuCuCu", "RuRuWuWu"):
        px, py = p["tileX"], p["tileY"]
        print("patch", p["item"], (px, py), "size", p.get("size"))
        # print occupancy map rows y-2..y+5, x-3..x+3
        for y in range(py - 2, py + 6):
            row = ""
            for x in range(px - 3, px + 4):
                if (x, y) == (px, py): row += "@"
                elif (x, y) in obs: row += "#"
                else: row += "."
            print("   y=%4d %s" % (y, row))
print("entities sample:", json.dumps(s["entities"][:5]))
