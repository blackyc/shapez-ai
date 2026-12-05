import json, urllib.request
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=30):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode()
    req = urllib.request.Request("http://127.0.0.1:8765/api/rpc", body, {"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=timeout+10).read()).get("result")
probe = [("balancer",60,100,0),("balancer",60,104,90),("underground_belt",66,100,0),
         ("filter",70,100,0),("filter",70,104,90),("storage",76,100,0)]
ents = [{"building":b,"x":x,"y":y,"rotation":r} for b,x,y,r in probe]
print("EXEC", rpc("execute_batch", {"entities": ents}))
code = r"""
const want = __PROBE__;
const out = [];
for (const w of want) {
  const e = root.map.getTileContent({x: w.x, y: w.y}, "regular");
  if (!e) { out.push({at: w.x + "," + w.y, missing: true, raw: !!root.map.getLowerLayerContentXY(w.x, w.y)}); continue; }
  const st = e.components.StaticMapEntity;
  const b = st.getTileSpaceBounds();
  const rec = {at: w.x + "," + w.y, bounds: [b.x, b.y, b.width, b.height], rot: st.rotation, variant: st.rotationVariant};
  const ej = e.components.ItemEjector, ac = e.components.ItemAcceptor;
  if (ej) rec.ej = ej.slots.map(s => [s.pos.x, s.pos.y, s.direction]);
  if (ac) rec.ac = ac.slots.map(s => [s.pos.x, s.pos.y, s.direction]);
  out.push(rec);
}
return out;
""".replace("__PROBE__", json.dumps([{"x":x,"y":y} for _,x,y,_ in probe]))
print("GEOM", json.dumps(rpc("eval_code", {"code": code}), ensure_ascii=False)[:1600])
print("CLEAN", rpc("delete_batch", {"coords": [{"x":x,"y":y} for _,x,y,_ in probe], "force": True}))
