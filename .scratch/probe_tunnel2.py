import json, urllib.request, time
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=30):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")
rpc("delete_batch", {"coords": [{"x":-99,"y":-11},{"x":-98,"y":-11}], "force": True})
ents = [
 {"building":"underground_belt","x":-99,"y":-11,"rotation":270},
 {"building":"belt","x":-98,"y":-11,"rotation":90},
]
print("EXEC", rpc("execute_batch", {"entities": ents}))
code = r"""
const pts = [[-104,-11],[-103,-11],[-99,-11],[-98,-11],[-97,-11]];
const out = [];
for (const p of pts) {
  const e = root.map.getTileContent({x: p[0], y: p[1]}, "regular");
  if (!e) { out.push(p[0]+","+p[1]+": empty"); continue; }
  const st = e.components.StaticMapEntity, belt = e.components.Belt, ej = e.components.ItemEjector;
  let s = p[0]+","+p[1]+" rot="+st.rotation;
  if (belt && belt.assignedPath) s += " items="+(belt.assignedPath.items||[]).length+" sp="+belt.assignedPath.spacingToFirstItem.toFixed(2);
  if (ej) s += " ej="+ej.slots.length;
  out.push(s);
}
return out;
"""
for i in range(2):
    time.sleep(8)
    print("S", i, json.dumps(rpc("eval_code", {"code": code}).get("result"), ensure_ascii=False)[:700])
