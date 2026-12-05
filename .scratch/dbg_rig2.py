
import json, time, urllib.request
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=20):
    data = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=data, headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=timeout + 10) as r:
        return json.loads(r.read().decode())
def E(b,x,y,rot):
    return {"building":b,"x":x,"y":y,"rotation":rot,"rotationVariant":0,"variant":"default","layer":"regular","originalRotation":rot}
add = [E("belt",-120,-117,90), E("belt",-123,-117,270)]
pf = rpc("preflight_check", {"entities": add})
print("PF:", json.dumps(pf)[:400])
print("EXEC:", json.dumps(rpc("execute_batch", {"entities": add}, timeout=30))[:300])
time.sleep(4)
for (x,y) in [(-120,-117),(-123,-117),(-121,-116),(-122,-116)]:
    r = rpc("inspect_tile", {"x":x,"y":y}, timeout=10)
    print((x,y), json.dumps(r.get("result"), ensure_ascii=False)[:220])
