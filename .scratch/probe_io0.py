
import json, time, urllib.request

def rpc(action, params=None, timeout=20):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout+10) as r:
        return json.loads(r.read().decode())

st = rpc("get_game_state")["result"]
print("level", st.get("level"), "goal", st.get("goal"), "entities", len(st.get("entities", [])))
patches = st.get("patches", [])
cu = []
for p in patches:
    items = p.get("items") or []
    if items and all(str(i).startswith("Cu") for i in items) and len(set(items)) == 1 and items[0] == "CuCuCuCu":
        cu.append((p.get("x"), p.get("y")))
print("Cu patches:", cu[:20], "count", len(cu))
