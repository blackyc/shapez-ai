
import json, time, urllib.request
URL = "http://127.0.0.1:8765/api/rpc"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def rpc(action, params=None, timeout=25):
    body = json.dumps({"action": action, "params": params or {}, "timeout": timeout}).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=timeout + 10) as r:
        return json.loads(r.read().decode("utf-8"))
def ok(res):
    if not res.get("success"):
        raise SystemExit("RPC FAIL: " + json.dumps(res)[:600])
    out = res["result"]
    while isinstance(out, dict) and set(out.keys()) <= {"success", "result"} and "result" in out:
        out = out["result"]
    return out

js = """
const coords = [[-9,7],[-9,6],[-9,5],[-8,5],[-8,4],[-9,4],[-9,3],[-9,2],[-9,1],[-9,0],[-8,0],[-9,-1],[-8,-1],[-7,-1],[-6,-1],[-5,-1],[-4,-1],[-3,-1],[-2,-1]];
const out = [];
for (const c of coords) {
  const x = c[0], y = c[1];
  const e = root.map.getLayerContentXY(x, y, "regular");
  const sc = e && e.components.StaticMapEntity;
  const o = { x: x, y: y, b: sc ? sc.getMetaBuilding().getId() : null };
  if (sc) { o.r = sc.rotation; o.v = sc.rotationVariant; o.o = sc.origin.x + "," + sc.origin.y; }
  const belt = e && e.components.Belt;
  if (belt) {
    const p = belt.assignedPath;
    o.path = p ? p.entityPath.length : 0;
    o.items = p ? p.items.length : 0;
    o.acc = p ? !!p.boundAcceptor : false;
  }
  out.push(o);
}
return out;
"""
v = ok(rpc("eval_code", {"code": js}))
if isinstance(v, str):
    print("RAW", v[:1500])
else:
    for row in v:
        print(json.dumps(row, ensure_ascii=False))
st = ok(rpc("get_game_state"))
print("goal", st.get("goal"), "entities", len(st.get("entities", [])), "rev", st.get("revision"))
