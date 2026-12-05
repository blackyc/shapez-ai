import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=20):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 8).read())

code = """
const gm = root.gameMode;
const defs = gm.getLevelDefinitions ? gm.getLevelDefinitions() : gm.levelDefinitions;
const out = [];
for (let i = 0; i < Math.min(defs.length, 12); i++) {
  const d = defs[i];
  let shape = null;
  try { shape = d.shape && d.shape.getIsFullShape ? String(d.shape) : (d.shape ? d.shape.toString() : null); } catch (e) { shape = 'ERR'; }
  out.push({ level: i + 1, shape: shape, required: d.required, });
}
return out;
"""
print(json.dumps(rpc("eval_code", {"code": code})["result"], ensure_ascii=False)[:1500])
