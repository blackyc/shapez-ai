import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=40):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")

state = rpc("get_game_state")
st = state.get("result", state)
ents = st.get("entities") or []
print("entities", len(ents), "counts", {})
from collections import Counter
print(Counter(e["building"] for e in ents))
coords = [[e["x"], e["y"]] for e in ents]
code = """
const pts = __PTS__;
const stats = {beltsWithItems: 0, beltItems: 0, machines: []};
for (const p of pts) {
  const e = root.map.getTileContent({x: p[0], y: p[1]}, "regular");
  if (!e) continue;
  const b = e.components.Belt, proc = e.components.ItemProcessor, ej = e.components.ItemEjector, ac = e.components.ItemAcceptor;
  if (b && b.assignedPath) {
    const n = (b.assignedPath.items||[]).length;
    if (n > 0) { stats.beltsWithItems++; stats.beltItems += n; }
  }
  if (proc && stats.machines.length < 40) {
    const slot = proc.slot;
    stats.machines.push({at: p[0]+","+p[1], type: proc.processorType,
      slotHasItem: !!(slot && slot.item), progress: slot ? +slot.progress.toFixed(2) : null,
      hasPath: slot ? !!slot.hasPath : null});
  }
}
return stats;
""".replace("__PTS__", json.dumps(coords[:600]))
res = rpc("eval_code", {"code": code})
print(json.dumps(res.get("result") if isinstance(res, dict) else res, ensure_ascii=False)[:3000])
