import json, urllib.request, time
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=30):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")

SCAN = [(-106,-11),(-105,-11),(-104,-11),(-103,-11),(-102,-11),(-101,-11),(-100,-11),(-99,-11),(-98,-11),(-97,-11)]
ents = [
 {"building":"miner","x":-106,"y":-11,"rotation":90},
 {"building":"belt","x":-105,"y":-11,"rotation":90},
 {"building":"belt","x":-104,"y":-11,"rotation":90},
 {"building":"underground_belt","x":-103,"y":-11,"rotation":90},
 {"building":"underground_belt","x":-99,"y":-11,"rotation":90},
 {"building":"belt","x":-98,"y":-11,"rotation":90},
 {"building":"trash","x":-97,"y":-11,"rotation":0},
]
print("PRE", rpc("preflight_check", {"entities": ents}))
print("EXEC", rpc("execute_batch", {"entities": ents}))
code = r"""
const pts = __PTS__;
const out = [];
for (const p of pts) {
  const e = root.map.getTileContent({x: p[0], y: p[1]}, "regular");
  if (!e) { out.push(p[0]+","+p[1]+": empty"); continue; }
  const st = e.components.StaticMapEntity;
  const belt = e.components.Belt;
  const proc = e.components.ItemProcessor;
  const ej = e.components.ItemEjector;
  const ac = e.components.ItemAcceptor;
  let s = p[0]+","+p[1]+" rot="+st.rotation+" var="+st.rotationVariant;
  if (belt) { const it = belt.assignedPath ? (belt.assignedPath.items||[]).length : -1; s += " items="+it+" sp="+(belt.assignedPath? belt.assignedPath.spacingToFirstItem.toFixed(2):"-"); }
  if (proc) s += " proc="+(proc.slot && proc.slot.item ? (proc.slot.item.getAsCopyableKey?proc.slot.item.getAsCopyableKey():"?") : "none");
  if (ej) s += " ej="+ej.slots.map(x=>x.direction+(x.item?"("+(x.item.getAsCopyableKey?x.item.getAsCopyableKey():"?")+")":"")).join("/");
  if (ac) s += " ac="+ac.slots.map(x=>x.direction).join("/");
  out.push(s);
}
return out;
""".replace("__PTS__", json.dumps([[x,y] for x,y in SCAN]))
for i in range(3):
    time.sleep(6)
    res = rpc("eval_code", {"code": code})
    print("SAMPLE", i, json.dumps(res.get("result") if isinstance(res, dict) else res, ensure_ascii=False)[:900])
