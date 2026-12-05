import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=40):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")

pts = [[3,-2],[2,-1],[1,-3],[6,-13],[7,-11],[-97,-11],[4,-3],[7,-12],[6,-10],[83,-24],[-7,-72],[3,-73]]
code = """
const pts = __PTS__;
const out = [];
for (const p of pts) {
  const e = root.map.getTileContent({x: p[0], y: p[1]}, "regular");
  if (!e) { out.push({at: p.join(","), empty: true}); continue; }
  const rec = {at: p.join(","), type: e.type, rot: e.rotation, variant: e.rotationVariant};
  const b = e.components.Belt;
  if (b && b.assignedPath) {
    const items = b.assignedPath.items || [];
    rec.items = items.length;
    rec.first = items.slice(0, 2).map(it => it.getAsCopyableKey ? it.getAsCopyableKey() : String(it));
    rec.spacing = +b.assignedPath.spacingToFirstItem.toFixed(2);
  }
  const proc = e.components.ItemProcessor;
  if (proc && proc.slot) rec.slot = {hasItem: !!proc.slot.item, progress: proc.slot.progress === undefined ? null : +proc.slot.progress.toFixed(2), item: proc.slot.item && proc.slot.item.getAsCopyableKey ? proc.slot.item.getAsCopyableKey() : null};
  const ej = e.components.ItemEjector;
  if (ej) rec.eject = ej.slots.map(s => ({at: s.pos.x + "," + s.pos.y, dir: s.direction, item: s.item && s.item.getAsCopyableKey ? s.item.getAsCopyableKey() : null}));
  const ac = e.components.ItemAcceptor;
  if (ac) rec.accept = ac.slots.map(s => ({f: s.filter && s.filter.getAsCopyableKey ? s.filter.getAsCopyableKey() : String(s.filter)}));
  out.push(rec);
}
return out;
""".replace("__PTS__", json.dumps(pts))
res = rpc("eval_code", {"code": code})
data = res.get("result") if isinstance(res, dict) else res
print(json.dumps(data, ensure_ascii=False)[:3000])
