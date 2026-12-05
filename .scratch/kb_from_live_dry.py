import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=15):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 5).read())

st = rpc("get_game_state")["result"]
ents = [e for e in st["entities"] if e.get("building") != "hub"]
print("chain entities", len(ents))
for e in ents:
    print(e.get("building"), e.get("x"), e.get("y"), "rot", e.get("rotation"),
          "rv", e.get("rotationVariant"), "var", e.get("variant"), "layer", e.get("layer"),
          "dir", e.get("direction"))
xs = [e["x"] for e in ents]; ys = [e["y"] for e in ents]
print("bbox", min(xs), min(ys), max(xs), max(ys))
print("hub", json.dumps(st.get("hub"), ensure_ascii=False))
print("goal", json.dumps(st.get("goal"), ensure_ascii=False))
