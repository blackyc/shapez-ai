import json, urllib.request
def rpc(action, params=None, timeout=20):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(req, timeout=timeout+10) as r:
        d = json.loads(r.read().decode())
    while isinstance(d, dict) and set(d.keys()) == {"success","result"}:
        d = d["result"]
    return d

print(rpc("execute_batch", {"entities": [
    {"building":"painter","x":120,"y":20,"rotation":0},
    {"building":"painter","x":120,"y":24,"rotation":90}]}))
js = """
const out = [];
for (const e of root.entityMgr.entities.values()) {
  const b = e.components.StaticMapEntity;
  if (!b || !e.components.ItemEjector) continue;
  const o = b.origin;
  if (o.x !== 120 || (o.y !== 20 && o.y !== 24)) continue;
  const bd = b.getTileSpaceBounds();
  out.push({ origin: [o.x, o.y], rot: b.rotation, bounds: [bd.x, bd.y, bd.w, bd.h],
    ej: e.components.ItemEjector.slots.map(s => [[s.pos.x, s.pos.y], s.direction]),
    ac: e.components.ItemAcceptor.slots.map(s => [[s.pos.x, s.pos.y], s.direction, String(s.filter && s.filter.type)]) });
}
return JSON.stringify(out);
"""
print(rpc("eval_code", {"code": js}))
print(rpc("delete_batch", {"coords": [{"x":120,"y":20},{"x":121,"y":20},{"x":120,"y":24},{"x":121,"y":25}]}))
