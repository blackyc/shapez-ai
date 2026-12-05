import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=30):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    try:
        return json.loads(op.open(req, timeout=timeout+10).read()).get("result")
    except Exception as e:
        return {"error": str(e)}

print("REWARDS", json.dumps(rpc("eval_code", {"code": "return ['reward_balancer','reward_splitter','reward_merger'].map(r => [r, root.hubGoals.isRewardUnlocked(r)]);"}), ensure_ascii=False))
ents = [
  {"building":"balancer","x":60,"y":80,"rotation":0,"variant":"splitter"},
  {"building":"balancer","x":64,"y":80,"rotation":0,"variant":"merger"},
]
print("EXEC", rpc("execute_batch", {"entities": ents}))
code = r"""
const out = [];
for (const p of [{x:60,y:80},{x:64,y:80}]) {
  const e = root.map.getTileContent(p, "regular");
  if (!e) { out.push(p.x + ": empty"); continue; }
  const st = e.components.StaticMapEntity, ej = e.components.ItemEjector, ac = e.components.ItemAcceptor;
  out.push({x: p.x, rot: st.rotation, var: st.rotationVariant, variant: st.getVariant ? st.getVariant() : "?",
    bounds: (() => { const b = st.getTileSpaceBounds(); return [b.x,b.y,b.w,b.h]; })(),
    ej: ej.slots.map(s => s.pos.x+","+s.pos.y+":"+s.direction),
    ac: ac.slots.map(s => s.pos.x+","+s.pos.y+":"+s.direction)});
}
return out;
"""
print("READ", json.dumps(rpc("eval_code", {"code": code}), ensure_ascii=False)[:1400])
print("DEL", rpc("delete_batch", {"coords": [{"x":60,"y":80},{"x":64,"y":80}], "force": True}))
