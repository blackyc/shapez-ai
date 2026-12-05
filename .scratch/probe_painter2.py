import json, urllib.request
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

code = """
const out = [];
for (const ent of root.entityMgr.entities) {
  if (ent.destroyed || ent.queuedForDestroy) continue;
  const sc = ent.components.StaticMapEntity;
  if (!sc) continue;
  if (Math.round(sc.origin.x) !== 30 || Math.round(sc.origin.y) !== 30) continue;
  const rec = { rot: sc.rotation, fx: !!ent.components.ItemProcessor, origin: [sc.origin.x, sc.origin.y] };
  try { rec.building = sc.getMetaBuilding().getId(); } catch (e) { rec.buildingErr = String(e); }
  try { rec.variant = sc.variant ? String(sc.variant) : null; } catch (e) {}
  const acc = ent.components.ItemAcceptor;
  const ej = ent.components.ItemEjector;
  const l2w = (v) => { try { const w = sc.localTileToWorld(v); return [Math.round(w.x), Math.round(w.y)]; } catch (e) { return null; } };
  rec.acceptors = acc && acc.slots ? acc.slots.map(s => ({ pos: [s.pos.x, s.pos.y], dir: s.direction, world: l2w(s.pos), filter: String(s.filter) })) : null;
  rec.ejectors = ej && ej.slots ? ej.slots.map(s => ({ pos: [s.pos.x, s.pos.y], dir: s.direction, world: l2w(s.pos) })) : null;
  rec.size = sc.getTileSize ? (function(){ const s = sc.getTileSize(); return [s.x, s.y]; })() : null;
  out.push(rec);
}
return out;
"""
print(json.dumps(rpc("eval_code", {"code": code}), ensure_ascii=False)[:2500])
