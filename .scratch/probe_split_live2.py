import json, urllib.request, time
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=30):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")
px, py = -46, 86
ents = [
    {"building":"miner","x":px,"y":py,"rotation":0},
    {"building":"belt","x":px,"y":py-1,"rotation":0},
    {"building":"balancer","x":px,"y":py-2,"rotation":0,"variant":"splitter"},
    {"building":"belt","x":px,"y":py-3,"rotation":0},
    {"building":"belt","x":px,"y":py-4,"rotation":0},
    {"building":"belt","x":px,"y":py-5,"rotation":0},
    {"building":"belt","x":px+1,"y":py-2,"rotation":90},
    {"building":"belt","x":px+2,"y":py-2,"rotation":90},
    {"building":"belt","x":px+3,"y":py-2,"rotation":90},
    {"building":"belt","x":px+4,"y":py-2,"rotation":90},
]
print("EXEC", rpc("execute_batch", {"entities": ents}))
code = """
const out = [];
for (let i = 0; i < 4; ++i) {
  for (const p of [[%d,%d],[%d,%d],[%d,%d],[%d,%d]]) {
    const e = root.map.getTileContent({x: p[0], y: p[1]}, "regular");
    const b = e && e.components.Belt;
    out.push(p[0]+","+p[1]+"=" + (b && b.assignedPath ? (b.assignedPath.items||[]).length : "-"));
  }
}
return out.join(" ");
""" % (px, py-3, px, py-5, px+1, py-2, px+3, py-2)
for i in range(3):
    time.sleep(9)
    print("S", i, rpc("eval_code", {"code": code}).get("result"))
print("CLEAN", rpc("delete_batch", {"coords": [{"x":e["x"],"y":e["y"]} for e in ents], "force": True}))
