import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=20):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type":"application/json"})
    env = json.loads(op.open(req, timeout=timeout+10).read())
    r = env.get("result")
    while isinstance(r, dict) and "result" in r and set(r.keys()) <= {"success","result"}:
        r = r["result"]
    return r
st = rpc("get_game_state")
near = [(e["x"], e["y"], e.get("building"), e.get("rotation")) for e in st["entities"] if 3 <= e["x"] <= 11 and 3 <= e["y"] <= 11]
print("entities near color patch:", sorted(near))
print("total", len(st["entities"]))
