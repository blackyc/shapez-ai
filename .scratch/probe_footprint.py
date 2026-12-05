import json, urllib.request, time
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=25):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type":"application/json"})
    env = json.loads(op.open(req, timeout=timeout+10).read())
    r = env.get("result")
    while isinstance(r, dict) and "result" in r and set(r.keys()) <= {"success","result"}:
        r = r["result"]
    return r

tests = [
    {"building":"cutter","x":60,"y":60,"rotation":0},
    {"building":"cutter","x":60,"y":64,"rotation":90},
    {"building":"cutter","x":60,"y":68,"rotation":180},
    {"building":"cutter","x":60,"y":72,"rotation":270},
    {"building":"painter","x":66,"y":60,"rotation":90},
    {"building":"painter","x":66,"y":64,"rotation":270},
    {"building":"stacker","x":66,"y":68,"rotation":0},
    {"building":"balancer","x":66,"y":72,"rotation":0},
]
for t in tests:
    t["variant"] = "default"
    t["layer"] = "default"
pf = rpc("preflight_check", {"entities": tests})
print("preflight", pf)
if pf.get("valid"):
    print("exec", rpc("execute_batch", {"entities": tests}))
    time.sleep(1.0)
    code = """
const out = [];
for (const ent of root.entityMgr.entities) {
  if (ent.destroyed) continue;
  const sc = ent.components.StaticMapEntity;
  if (!sc) continue;
  const b = sc.getTileSpaceBounds();
  if (b.x < 55 || b.x > 75 || b.y < 55 || b.y > 80) continue;
  let id = '?';
  try { id = sc.getMetaBuilding().getId(); } catch (e) {}
  out.push({ id: id, rot: sc.rotation, origin: [Math.round(sc.origin.x), Math.round(sc.origin.y)], bounds: [b.x, b.y, b.w, b.h] });
}
return out;
"""
    print(json.dumps(rpc("eval_code", {"code": code}), ensure_ascii=False))
    coords = [{"x": t["x"], "y": t["y"]} for t in tests]
    print("cleanup", rpc("delete_batch", {"coords": coords}))
