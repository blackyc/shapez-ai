import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=15):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 5).read())
env = rpc("get_game_state")
st = env.get("result") if isinstance(env, dict) else None
print("envelope keys", list(env)[:6])
if not isinstance(st, dict):
    print("raw", json.dumps(env)[:400]); raise SystemExit
print("ready", st.get("ready"), "level", st.get("level"), "rev", st.get("revision"), "fps", st.get("fps"))
print("goal", json.dumps(st.get("goal"), ensure_ascii=False))
print("entities", len(st.get("entities") or []))
types = {}
for e in st.get("entities") or []:
    types[e.get("building")] = types.get(e.get("building"), 0) + 1
print("by type", json.dumps(types, ensure_ascii=False))
