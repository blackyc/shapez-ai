import json, urllib.request
def rpc(action, params=None):
    body = json.dumps({"action": action, "params": params or {}, "timeout": 20}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=body, headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=25) as r:
        return json.loads(r.read().decode())
st = rpc("get_game_state")
st = st.get("result", st)
print("keys:", sorted(st.keys()))
for k in ("gameVersion","version","edition","upgrades","upgradeTiers","unlockedBuildings","mods","level","goal"):
    if k in st:
        v = st[k]
        s = json.dumps(v, ensure_ascii=False)
        print(k, "=", s[:300])
