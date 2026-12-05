import json, urllib.request
def rpc(action, params=None, timeout=15):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(req, timeout=timeout+5) as r:
        return json.loads(r.read().decode())
print(json.dumps(rpc("get_upgrades"), ensure_ascii=False)[:3000])
