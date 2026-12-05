
import json, urllib.request
def rpc(action, params=None, timeout=20):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout+10) as r:
        return json.loads(r.read().decode())
st = rpc("get_game_state")["result"]
p = st["patches"][0]
print(json.dumps(p, ensure_ascii=False))
cu = [(q.get("x"), q.get("y"), q.get("shape") or q.get("item") or q.get("type")) for q in st["patches"]]
from collections import Counter
print(Counter(t for _,_,t in cu))
cu4 = [(x,y) for x,y,t in cu if t == "CuCuCuCu"]
print("CuCuCuCu patches:", cu4)
