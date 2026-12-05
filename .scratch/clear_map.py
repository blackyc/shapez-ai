import json, urllib.request, time
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def http(path, body=None, timeout=60, method=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request("http://127.0.0.1:8765"+path, data=data,
        headers={"Content-Type":"application/json"}, method=method or ("POST" if data else "GET"))
    return json.loads(op.open(req, timeout=timeout).read())

st = http("/api/current_state")
state = st.get("state") or st
print("LEVEL", state.get("level"), "GOAL", json.dumps(state.get("goal"), ensure_ascii=False), "entities", len(state.get("entities") or []), "rev", state.get("revision"))
ents = state.get("entities") or []
coords = [{"x": int(e["x"]), "y": int(e["y"])} for e in ents if e.get("building") not in ("hub","SkHubBuilding")]
print("to delete", len(coords))
def rpc(action, params=None, timeout=60):
    env = http("/api/rpc", {"action": action, "params": params or {}, "timeout": timeout})
    r = env.get("result")
    while isinstance(r, dict) and set(r.keys()) <= {"success","result"} and "result" in r:
        r = r["result"]
    return r
if coords:
    print("delete", rpc("delete_batch", {"coords": coords}))
time.sleep(1)
st = http("/api/current_state"); state = st.get("state") or st
print("after: entities", len(state.get("entities") or []), "delivered", (state.get("goal") or {}).get("delivered"), "rev", state.get("revision"))
