
import json, time, urllib.request
URL = "http://127.0.0.1:8765/api/rpc"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=25):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=timeout + 10) as r:
        return json.loads(r.read().decode("utf-8"))
def ok(res):
    if not res.get("success"):
        raise SystemExit("RPC FAIL: " + json.dumps(res)[:600])
    out = res["result"]
    while isinstance(out, dict) and "result" in out and set(out.keys()) <= {"success", "result"}:
        out = out["result"]
    return out

js = """
const res = {};
const mine = root.map.getLowerLayerContentXY(-9, 7);
res.patch = mine ? (mine.item || mine.definition || String(mine)) : null;
const e = root.map.getLayerContentXY(-9, 7, "regular");
const msc = e && e.components.StaticMapEntity;
res.miner = !!msc;
const miner = e && e.components.Miner;
if (miner) {
  res.minerInfo = { chain: miner.chainLength, slot: miner.slot ? { progress: miner.slot.progress, item: $shapeToStringSafe(miner.slot.item) } : null };
}
function $shapeToStringSafe(it) { try { return it ? String(it.key || it) : null; } catch (err) { return "err"; } }
const c1 = root.map.getLayerContentXY(-9, 5, "regular");
res.cutter1 = {};
if (c1) {
  const ej = c1.components.ItemEjector, ac = c1.components.ItemAcceptor;
  res.cutter1.ej = ej ? ej.slots.map(function(s){ return { pos: s.pos.x + "," + s.pos.y, dir: s.direction, item: $shapeToStringSafe(s.item), dest: s.cachedTargetEntity ? "e" : null, to: s.cachedBeltPath ? "belt" : (s.cachedDestSlot ? "slot" : "none") }; }) : null;
  res.cutter1.ac = ac ? ac.slots.map(function(s){ return { pos: s.pos.x + "," + s.pos.y, dir: s.direction, hasItem: s.item ? 1 : 0 }; }) : null;
}
const c2 = root.map.getLayerContentXY(-9, 0, "regular");
res.cutter2 = {};
if (c2) {
  const ej2 = c2.components.ItemEjector;
  res.cutter2.ej = ej2 ? ej2.slots.map(function(s){ return { pos: s.pos.x + "," + s.pos.y, dir: s.direction, item: $shapeToStringSafe(s.item), to: s.cachedBeltPath ? "belt" : (s.cachedDestSlot ? "slot" : (s.cachedTargetEntity ? "ent" : "none")) }; }) : null;
}
const rot = root.map.getLayerContentXY(-9, 2, "regular");
res.rotater = !!rot;
if (rot) { const rej = rot.components.ItemEjector; res.rotaterEj = rej ? rej.slots.map(function(s){ return { item: $shapeToStringSafe(s.item), to: s.cachedBeltPath ? "belt" : "none" }; }) : null; }
const belts = [[-9,6],[-9,4],[-9,3],[-9,1],[-8,-1],[-3,-1]];
res.belts = belts.map(function(c){
  const b = root.map.getLayerContentXY(c[0], c[1], "regular");
  const bc = b && b.components.Belt;
  if (!bc) return { at: c.join(","), none: true };
  const p = bc.assignedPath;
  return { at: c.join(","), dir: bc.direction, len: p ? p.entityPath.length : 0, items: p ? p.items.length : 0,
           spacing: p ? Math.round(p.spacingToFirstItem * 100) / 100 : null,
           acc: p ? !!p.boundAcceptor : false, accName: p && p.boundAcceptor ? p.boundAcceptor.getMetaBuilding().getId() : null };
});
return res;
"""
for i in range(3):
    v = ok(rpc("eval_code", {"code": js}))
    print("--- sample", i)
    print(json.dumps(v, ensure_ascii=False)[:2500])
    st = ok(rpc("get_game_state"))
    print("goal", st.get("goal"))
    if i < 2:
        time.sleep(9)
