import json, time, urllib.request
def rpc(action, params=None, timeout=25):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(req, timeout=timeout+10) as r:
        d = json.loads(r.read().decode())
    while isinstance(d, dict) and set(d.keys()) == {"success","result"}:
        d = d["result"]
    return d

rig = [
  {"building":"miner","x":58,"y":58,"rotation":90},
  {"building":"belt","x":59,"y":58,"rotation":90},
  {"building":"belt","x":60,"y":58,"rotation":90},
  {"building":"belt","x":60,"y":59,"rotation":0},
  {"building":"belt","x":60,"y":60,"rotation":90},
  {"building":"belt","x":61,"y":60,"rotation":90},
  {"building":"trash","x":62,"y":60},
]
print("place", rpc("execute_batch", {"entities": rig}))

js = """
const want = [[59,58],[60,58],[60,59],[60,60],[61,60]];
const out = [];
for (const e of root.entityMgr.entities.values()) {
  const b = e.components.StaticMapEntity;
  if (!b) continue;
  const o = b.origin;
  if (!want.some(w => w[0] === o.x && w[1] === o.y)) continue;
  const belt = e.components.Belt;
  const p = belt && belt.assignedPath;
  out.push({tile:[o.x,o.y], rot:b.rotation, rv:b.rotationVariant, hasPath: !!p,
            sp: p ? +p.spacingToFirstItem.toFixed(2) : null, items: p ? p.items.size : null});
}
return JSON.stringify(out);
"""
for i in range(3):
    time.sleep(10)
    print(i, rpc("eval_code", {"code": js}))
print("cleanup", rpc("delete_batch", {"coords": [{"x":58,"y":58},{"x":59,"y":58},{"x":60,"y":58},{"x":60,"y":59},{"x":60,"y":60},{"x":61,"y":60},{"x":62,"y":60}]}))
