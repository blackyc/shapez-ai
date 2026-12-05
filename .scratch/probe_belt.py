
import json, time, urllib.request
def rpc(action, params=None, timeout=25):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout+10) as r:
        return json.loads(r.read().decode())

st = rpc("get_game_state")["result"]
ents = {(e["x"], e["y"]) for e in st["entities"]}
cands = [(p["tileX"], p["tileY"]) for p in st["patches"] if p.get("item") == "CuCuCuCu"]
pick = None
for (px, py) in cands:
    need = [(px, py)] + [(px+i, py) for i in range(1, 8)]
    if all(t not in ents for t in need):
        pick = (px, py, need); break
print("pick", pick[:2] if pick else None)
px, py, need = pick
specs = [{"building":"miner","x":px,"y":py,"rotation":90}]
for i in range(1, 7):
    specs.append({"building":"belt","x":px+i,"y":py,"rotation":90})
# rotation round-trip probes, isolated row
specs.append({"building":"belt","x":px+1,"y":py+3,"rotation":0})
specs.append({"building":"belt","x":px+2,"y":py+3,"rotation":180})
specs.append({"building":"belt","x":px+3,"y":py+3,"rotation":270})
print("pre", json.dumps(rpc("preflight_check", {"entities": specs}))[:300])
print("exec", json.dumps(rpc("execute_batch", {"entities": specs}))[:300])

def row(tag):
    out = []
    for i in range(1, 8):
        r = rpc("inspect_tile", {"x":px+i,"y":py})["result"]
        e = r.get("entity"); k = (r.get("lower") or {}).get("key")
        out.append("%s%s" % (("r"+str(e.get("rotation"))) if e else "--", ("+"+k[2:4]) if k else ""))
    probe = []
    for i, rot in ((1,0),(2,180),(3,270)):
        r = rpc("inspect_tile", {"x":px+i,"y":py+3})["result"]
        e = r.get("entity")
        probe.append("%s->%s" % (rot, e.get("rotation") if e else None))
    print(tag, " | ".join("%-10s" % c for c in out), " probes:", probe)

row("t=0 ")
for i in range(4):
    time.sleep(3); row("t=%2ds" % (3*(i+1)))
