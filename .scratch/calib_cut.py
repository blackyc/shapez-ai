
import json, sys, time, urllib.request
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=20):
    data = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", data=data, headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=timeout + 10) as r:
        return json.loads(r.read().decode())

def E(b, x, y, rot):
    return {"building": b, "x": x, "y": y, "rotation": rot, "rotationVariant": 0,
            "variant": "default", "layer": "regular", "originalRotation": rot}

# Rig A: patch (-121,-119) flow SOUTH
A = [E("miner", -121, -119, 180), E("belt", -121, -118, 180),
     E("cutter", -121, -117, 180),
     E("belt", -121, -116, 180), E("belt", -122, -116, 180)]
# Rig B: patch (-109,139) flow NORTH
B = [E("miner", -109, 139, 0), E("belt", -109, 138, 0),
     E("cutter", -109, 137, 0),
     E("belt", -109, 136, 0), E("belt", -108, 136, 0)]
# Rig C: patch (-90,134) flow EAST
C = [E("miner", -90, 134, 90), E("belt", -89, 134, 90),
     E("cutter", -88, 134, 90),
     E("belt", -87, 134, 90), E("belt", -87, 135, 90)]

ents = A + B + C
pf = rpc("preflight_check", {"entities": ents})
print("PREFLIGHT:", json.dumps(pf)[:1200])
res = rpc("execute_batch", {"entities": ents}, timeout=30)
print("EXEC:", json.dumps(res)[:600])
time.sleep(4)
probes = {
  "A_south_out1": (-121, -116), "A_south_out2": (-122, -116),
  "B_north_out1": (-109, 136), "B_north_out2": (-108, 136),
  "C_east_out1": (-87, 134),  "C_east_out2": (-87, 135),
}
for name, (x, y) in probes.items():
    r = rpc("inspect_tile", {"x": x, "y": y}, timeout=10)
    low = (r.get("result") or {}).get("lower")
    print(name, (x, y), "->", json.dumps(low, ensure_ascii=False))
