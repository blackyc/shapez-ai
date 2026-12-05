import json, sys, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=15):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 5).read())
st = rpc("get_game_state")["result"]
items = {}
for p in st["patches"]:
    items.setdefault((p["item"], p["type"]), []).append((p["tileX"], p["tileY"], p.get("size")))
print("goal", json.dumps(st["goal"]), "level", st["level"])
for k, v in sorted(items.items()):
    print(k, len(v), v[:3])
