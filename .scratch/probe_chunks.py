import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=30):
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc",
        data=json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode(),
        headers={"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout + 10).read())

code = """
const m = root.map;
const store = m.chunksById;
const isMap = typeof store.get === 'function' && typeof store.keys === 'function';
const ids = isMap ? Array.from(store.keys()) : Object.keys(store);
const items = {};
const cr = [];
for (const id of ids) {
  const ch = isMap ? store.get(id) : store[id];
  if (!ch || !ch.patches) continue;
  for (const p of ch.patches) {
    const item = p.item;
    items[item] = (items[item] || 0) + 1;
    if (String(item).indexOf('Cr') >= 0 || String(item).toLowerCase().indexOf('crystal') >= 0) {
      cr.push({ item: item, chunkX: ch.x, chunkY: ch.y, x: Math.round(ch.tileX + p.pos.x), y: Math.round(ch.tileY + p.pos.y), size: p.size });
    }
  }
}
return { chunkCount: ids.length, distinct: Object.keys(items).length, items: items, cr: cr.slice(0, 10), crCount: cr.length };
"""
env = rpc("eval_code", {"code": code})
res = env.get("result")
if isinstance(res, dict) and "success" in res and "result" in res:
    res = res["result"]
print(json.dumps(res, ensure_ascii=False)[:1600])
