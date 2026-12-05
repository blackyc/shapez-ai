import json, sys, urllib.request
from pathlib import Path
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=15):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 5).read())
st = rpc("get_game_state")["result"]
p = st["patches"]
print("type", type(p).__name__, "len", len(p))
print(json.dumps(p[:2] if isinstance(p, list) else list(p.items())[:2], ensure_ascii=False)[:400])
