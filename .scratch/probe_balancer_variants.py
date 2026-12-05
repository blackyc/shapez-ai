import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=30):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")

ents = [{"building":"balancer","x":60+4*i,"y":80,"rotation":0,"rotationVariant":i} for i in range(4)]
print("PRE", rpc("preflight_check", {"entities": ents}))
print("EXEC", rpc("execute_batch", {"entities": ents}))
code = r"""
const out = [];
for (let i = 0; i < 4; ++i) {
  const p = {x: 60 + 4*i, y: 80};
  const e = root.map.getTileContent(p, "regular");
  if (!e) { out.push(p.x + ": empty"); continue; }
  const st = e.components.StaticMapEntity, ej = e.components.ItemEjector, ac = e.components.ItemAcceptor;
  const dirToV = {top:{x:0,y:-1}, right:{x:1,y:0}, bottom:{x:0,y:1}, left:{x:-1,y:0}};
  const w = (local, dir) => {
    const wl = st.localTileToWorld(local);
    const dv = dirToV[dir];
    return (wl.x + dv.x) + "," + (wl.y + dv.y);
  };
  out.push({x: p.x, rot: st.rotation, var: st.rotationVariant,
    ej: ej ? ej.slots.map(s => ({local: s.pos.x+","+s.pos.y, dir: s.direction, world: w(s.pos, s.direction)})) : null,
    ac: ac ? ac.slots.map(s => ({local: s.pos.x+","+s.pos.y, dir: s.direction, target: w(s.pos, s.direction)})) : null,
    bounds: (() => { const b = st.getTileSpaceBounds(); return [b.x, b.y, b.w, b.h]; })()});
}
return out;
"""
print(json.dumps(rpc("eval_code", {"code": code}), ensure_ascii=False)[:2500])
print("DEL", rpc("delete_batch", {"coords": [{"x":60+4*i,"y":80} for i in range(4)], "force": True}))
