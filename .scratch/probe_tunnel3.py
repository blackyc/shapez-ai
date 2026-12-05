import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=30):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")
code = r"""
const out = [];
for (const p of [[-103,-11],[-99,-11]]) {
  const e = root.map.getTileContent({x: p[0], y: p[1]}, "regular");
  if (!e) { out.push({at: p, missing: true}); continue; }
  const rec = {at: p, comps: Object.keys(e.components)};
  for (const [k, c] of Object.entries(e.components)) {
    if (!c || typeof c !== "object") continue;
    const info = {};
    for (const [kk, vv] of Object.entries(c)) {
      if (vv === null || typeof vv === "number" || typeof vv === "string" || typeof vv === "boolean") info[kk] = vv;
      else if (vv && vv.constructor && /^(Array|Object)$/.test(vv.constructor.name)) info[kk] = Array.isArray(vv) ? "array[" + vv.length + "]" : "obj";
      else if (vv) info[kk] = "instance:" + (vv.constructor ? vv.constructor.name : "?");
    }
    rec[k] = info;
  }
  out.push(rec);
}
return out;
"""
print(json.dumps(rpc("eval_code", {"code": code}), ensure_ascii=False)[:2600])
