import json, urllib.request, time
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=20):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type":"application/json"})
    env = json.loads(op.open(req, timeout=timeout+10).read())
    r = env.get("result")
    while isinstance(r, dict) and "result" in r and set(r.keys()) <= {"success","result"}:
        r = r["result"]
    return r

print(rpc("preflight_check", {"entities":[{"building":"painter","x":30,"y":30,"rotation":0,"variant":"default","layer":"default"}]}))
print(rpc("execute_batch", {"entities":[{"building":"painter","x":30,"y":30,"rotation":0,"variant":"default","layer":"default"}]}))
time.sleep(0.5)

code = """
const out = [];
for (const ent of root.entityMgr.entities) {
  if (ent.destroyed || ent.queuedForDestroy) continue;
  const sc = ent.components.StaticMapEntity;
  if (!sc) continue;
  const mb = sc.getMetaBuilding();
  if (!mb || mb.getId() !== 'painter') continue;
  const rec = { rot: sc.rotation, variant: sc.getVariant(), x: sc.origin.x, y: sc.origin.y };
  const acc = ent.components.ItemAcceptor;
  const ej = ent.components.ItemEjector;
  rec.acceptors = acc && acc.slots ? acc.slots.map(s => ({ pos: [s.pos.x, s.pos.y], dir: s.direction, world: [Math.round(sc.localTileToWorld(s.pos).x), Math.round(sc.localTileToWorld(s.pos).y)], filter: s.filter })) : null;
  rec.ejectors = ej && ej.slots ? ej.slots.map(s => ({ pos: [s.pos.x, s.pos.y], dir: s.direction, world: [Math.round(sc.localTileToWorld(s.pos).x), Math.round(sc.localTileToWorld(s.pos).y)] })) : null;
  const size = mb.getDimensions ? mb.getDimensions() : null;
  rec.size = size ? [size.x, size.y] : null;
  out.push(rec);
}
return out;
"""
res = rpc("eval_code", {"code": code})
print(json.dumps(res, ensure_ascii=False)[:2500])
