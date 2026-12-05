import json, sys, urllib.request, itertools
sys.path.insert(0, "E:/shapez-AI/shapez-ai/python")
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=20):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 5).read()).get("result")
st = rpc("get_game_state")
P = {}
for p in st.get("patches") or []:
    k = p.get("item"); k = k if isinstance(k, str) else str(k)
    P.setdefault(k, []).append((p.get("tileX"), p.get("tileY"), p.get("size")))
for k in ("red", "blue", "CuCuCuCu"):
    print(k, sorted(P.get(k) or [])[:16])
pairs = []
for r in P.get("red") or []:
    for b in P.get("blue") or []:
        d = abs(r[0]-b[0])+abs(r[1]-b[1])
        pairs.append((d, (r[0],r[1]), (b[0],b[1])))
pairs.sort()
print("closest red-blue pairs:", pairs[:5])
