
import json, time, urllib.request
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=20):
    data = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=data, headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=timeout + 10) as r:
        return json.loads(r.read().decode())
tiles = [(-121,-119),(-121,-118),(-121,-117),(-122,-117),(-121,-116),(-122,-116),(-120,-116)]
for (x,y) in tiles:
    r = rpc("inspect_tile", {"x": x, "y": y}, timeout=10)
    print((x,y), json.dumps(r.get("result"), ensure_ascii=False)[:300])
