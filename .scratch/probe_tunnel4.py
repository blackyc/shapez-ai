import json, urllib.request, time
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=30):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")
print("DEL", rpc("delete_batch", {"coords": [{"x":-99,"y":-11}], "force": True}))
ents = [{"building":"underground_belt","x":-99,"y":-11,"rotation":90,"rotationVariant":1}]
print("EXEC", rpc("execute_batch", {"entities": ents}))
code = r"""
const pts = [[-104,-11],[-103,-11],[-99,-11],[-98,-11]];
const out = [];
for (const p of pts) {
  const e = root.map.getTileContent({x: p[0], y: p[1]}, "regular");
  if (!e) { out.push(p[0]+","+p[1]+": empty"); continue; }
  const st = e.components.StaticMapEntity, belt = e.components.Belt, ub = e.components.UndergroundBelt;
  let s = p[0]+","+p[1]+" rot="+st.rotation+" var="+st.rotationVariant;
  if (ub) s += " mode="+ub.mode+" pend="+ub.pendingItems.length;
  if (belt && belt.assignedPath) s += " items="+(belt.assignedPath.items||[]).length;
  out.push(s);
}
return out;
"""
for i in range(3):
    time.sleep(7)
    print("S", i, json.dumps(rpc("eval_code", {"code": code}).get("result"), ensure_ascii=False)[:600])
